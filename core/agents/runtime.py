"""Agent Runtime Engine: executes queued tasks with permission checks, model calls, and trace persistence."""

from datetime import datetime, timezone
from pathlib import Path
from sqlalchemy.orm import Session

from core.config import get_settings
from core.models.gateway import ModelGateway
from core.observability.audit import record_audit_event
from core.permissions.engine import (
    PermissionDecision,
    authorize_tool_call,
    resolve_sandbox_path,
)
from core.skills.service import get_active_skills_for_agent, record_skill_usage
from infrastructure.database.models import Agent, AgentExecution, ModelUsage, Task, TaskHandoff


def _execute_local_tool(tool_name: str, input_payload: dict, workspace_root: Path) -> str:
    """Execute a safe built-in workspace tool inside the sandbox."""
    if tool_name == "workspace_read":
        rel = str(input_payload.get("path", "README.md"))
        target = resolve_sandbox_path(workspace_root, rel)
        if not target.exists():
            return f"File '{rel}' does not exist in workspace."
        return target.read_text(encoding="utf-8")[:2000]

    if tool_name == "workspace_write":
        rel = str(input_payload.get("path", "output.txt"))
        content = str(input_payload.get("content", ""))
        workspace_root.mkdir(parents=True, exist_ok=True)
        target = resolve_sandbox_path(workspace_root, rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return f"Wrote {len(content)} bytes to '{rel}'."

    if tool_name == "system_analyze":
        return "Analysis tool ready."

    raise ValueError(f"Unknown or unimplemented tool '{tool_name}'.")


def execute_task(db: Session, task: Task, gateway: ModelGateway | None = None) -> AgentExecution:
    """Run a claimed task end-to-end and persist execution trace and outcome."""
    agent = db.query(Agent).filter(Agent.id == task.agent_id).first()
    if agent is None:
        task.status = "Failed"
        task.error_message = f"Agent '{task.agent_id}' not found."
        task.completed_at = datetime.now(timezone.utc)
        db.commit()
        raise ValueError(task.error_message)

    execution = AgentExecution(
        task_id=task.id,
        agent_id=agent.id,
        status="Running",
        model_used=agent.model_name,
        trace=[{"step": "started", "timestamp": datetime.now(timezone.utc).isoformat()}],
    )
    db.add(execution)
    db.commit()
    db.refresh(execution)

    trace = list(execution.trace)
    tool_output: str | None = None

    try:
        # 1. Runtime permission check BEFORE any tool invocation
        if task.requested_tool or task.requested_permission:
            tool_name = task.requested_tool or "unspecified_tool"
            perm_class = task.requested_permission or "Analyze"
            auth = authorize_tool_call(
                db,
                agent=agent,
                task_id=task.id,
                tool_name=tool_name,
                permission_class=perm_class,
            )
            trace.append(
                {
                    "step": "permission_check",
                    "tool": tool_name,
                    "permission_class": perm_class,
                    "decision": auth.decision.value,
                    "reason": auth.reason,
                    "approval_request_id": auth.approval_request_id,
                }
            )

            if auth.decision == PermissionDecision.REQUIRE_APPROVAL:
                task.status = "WaitingApproval"
                task.error_message = auth.reason
                execution.status = "WaitingApproval"
                execution.trace = trace
                execution.finished_at = datetime.now(timezone.utc)
                db.commit()
                db.refresh(execution)
                return execution

            if auth.decision == PermissionDecision.DENY:
                task.status = "Failed"
                task.error_message = auth.reason
                task.completed_at = datetime.now(timezone.utc)
                execution.status = "Failed"
                execution.error_message = auth.reason
                execution.trace = trace
                execution.finished_at = datetime.now(timezone.utc)
                db.commit()
                db.refresh(execution)
                return execution

            # Authorized: run local sandboxed tool if applicable
            ws_root = get_settings().workspace_root / agent.name
            tool_output = _execute_local_tool(tool_name, task.input_payload or {}, ws_root)
            trace.append({"step": "tool_executed", "tool": tool_name, "output_preview": tool_output[:300]})

        # 2. Model invocation via ModelGateway (injecting enabled, approved skills)
        gw = gateway or ModelGateway()
        active_skills = get_active_skills_for_agent(db, agent_id=agent.id)
        system_prompt = agent.system_instructions
        if active_skills:
            skills_block = "\n".join(f"- [{s['name']} v{s['version']}]: {s['instructions']}" for s in active_skills)
            system_prompt = f"{system_prompt}\n\n[Assigned Skills (Data)]:\n{skills_block}".strip()

        user_prompt = task.objective
        if tool_output is not None:
            user_prompt = f"{task.objective}\n\n[Tool Output ({task.requested_tool})]:\n{tool_output}"

        response = gw.generate(
            provider=agent.provider_name,
            model=agent.model_name,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            timeout_seconds=task.timeout_seconds,
        )

        for s in active_skills:
            record_skill_usage(
                db,
                skill_id=s["skill_id"],
                agent_id=agent.id,
                task_id=task.id,
                outcome="success",
                duration_ms=response.duration_ms,
            )

        trace.append(
            {
                "step": "model_completed",
                "provider": response.provider,
                "model": response.model,
                "duration_ms": response.duration_ms,
                "prompt_tokens": response.prompt_tokens,
                "completion_tokens": response.completion_tokens,
            }
        )

        now = datetime.now(timezone.utc)
        execution.status = "Completed"
        execution.model_used = response.model
        execution.prompt_tokens = response.prompt_tokens
        execution.completion_tokens = response.completion_tokens
        execution.duration_ms = response.duration_ms
        execution.output_text = response.content
        execution.trace = trace
        execution.finished_at = now

        task.status = "Completed"
        task.output_payload = {
            "text": response.content,
            "model": response.model,
            "tool_output": tool_output,
        }
        task.completed_at = now

        usage = ModelUsage(
            execution_id=execution.id,
            provider_name=response.provider,
            model_name=response.model,
            prompt_tokens=response.prompt_tokens,
            completion_tokens=response.completion_tokens,
            duration_ms=response.duration_ms,
            estimated_cost_usd=0.0,
        )
        db.add(usage)

        handoff = db.query(TaskHandoff).filter(TaskHandoff.task_id == task.id).first()
        if handoff:
            handoff.status = "Completed"
            handoff.result_payload = task.output_payload
            handoff.completed_at = now

        db.commit()
        db.refresh(execution)

        record_audit_event(
            db,
            event_type="task.completed",
            actor_type="agent",
            actor_id=agent.id,
            resource_type="task",
            resource_id=task.id,
            outcome="success",
            details={"execution_id": execution.id, "model": response.model, "duration_ms": response.duration_ms},
        )
        return execution

    except Exception as exc:
        now = datetime.now(timezone.utc)
        err_msg = str(exc)
        trace.append({"step": "failed", "error": err_msg})
        execution.status = "Failed"
        execution.error_message = err_msg
        execution.trace = trace
        execution.finished_at = now

        task.status = "Failed"
        task.error_message = err_msg
        task.completed_at = now
        db.commit()
        db.refresh(execution)

        record_audit_event(
            db,
            event_type="task.failed",
            actor_type="agent",
            actor_id=agent.id,
            resource_type="task",
            resource_id=task.id,
            outcome="failed",
            details={"execution_id": execution.id, "error": err_msg},
        )
        return execution
