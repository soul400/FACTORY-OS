"""Fenced runtime with permission checks, bounded model usage and durable effects."""
import hashlib
import logging
import os
import tempfile
from datetime import datetime, timezone
import time
from pathlib import Path
import httpx
from sqlalchemy.orm import Session

from core.agents.budget import BudgetExceeded, BudgetLimits, estimate_tokens, reserve_generation
from core.config import get_settings
from core.factory.resources import reserve as reserve_factory, settle as settle_factory, settle_open
from core.factory.service import is_internal, model_policy, reviewed_context
from core.companies.service import ScopeDenied, effective_agent, scoped_workspace, runtime_memories
from core.models.gateway import ModelGateway, ModelGatewayError
from core.observability.audit import record_audit_event
from core.orchestration.lifecycle import (
    LostLease, audit, bounded_failure, clear_lease, now, owned_task, reconcile_parent,
)
from core.permissions.engine import PermissionDecision, authorize_tool_call, resolve_sandbox_path, action_digest, TOOL_PERMISSIONS
from core.skills.service import get_active_skills_for_agent, record_skill_usage
from infrastructure.database.models import (
    Agent, AgentExecution, ApprovalRequest, Memory, ModelUsage, ResourceBudget, Task,
    TaskHandoff, ToolEffect, PermissionPolicy,
)


class RuntimeDenied(RuntimeError):
    def __init__(self, message, category="permission_denied"):
        super().__init__(message)
        self.category = category


class Cancelled(RuntimeError):
    pass


def _execute_local_tool(tool_name: str, input_payload: dict, workspace_root: Path) -> str:
    if tool_name == "workspace_read":
        target = resolve_sandbox_path(workspace_root, str(input_payload.get("path", "README.md")))
        if not target.exists():
            return "File does not exist in workspace."
        with target.open("r", encoding="utf-8") as handle:
            return handle.read(2000)
    if tool_name == "workspace_write":
        workspace_root.mkdir(parents=True, exist_ok=True)
        target = resolve_sandbox_path(workspace_root, str(input_payload.get("path", "output.txt")))
        content = str(input_payload.get("content", "")).encode()
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as handle:
                temporary = Path(handle.name)
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, target)
        finally:
            if temporary and temporary.exists():
                temporary.unlink()
        return f"Wrote {len(content)} bytes (sha256={hashlib.sha256(content).hexdigest()})"
    if tool_name == "system_analyze":
        return "Analysis tool ready."
    raise RuntimeDenied("Unknown tool")


def _check_policy(db, task):
    if task.status == "CancellationRequested":
        raise Cancelled()
    if getattr(task, "assignment_id", None) and getattr(task, "company_id", None):
        from infrastructure.database.models import EmployeeMobilityRequest
        mob = (
            db.query(EmployeeMobilityRequest)
            .filter(
                EmployeeMobilityRequest.destination_assignment_id == task.assignment_id,
                EmployeeMobilityRequest.destination_company_id == task.company_id,

            )
            .first()
        )
        if mob is not None:
            now_dt = datetime.now(timezone.utc)
            if mob.status != ("InProgress" if mob.mobility_type == "TemporarySecondment" else "Completed") or now_dt < mob.start_at or (mob.end_at is not None and now_dt >= mob.end_at):
                raise RuntimeDenied("Secondment period is not active", category="mobility_expired")
            from core.mobility.service import evaluate_qualification_gaps
            if not evaluate_qualification_gaps(
                db, employee_id=mob.employee_id, revision_id=mob.revision_id,
                destination_company_id=mob.destination_company_id, destination_role=mob.destination_role,
                destination_unit_id=mob.destination_unit_id, binding_id=mob.binding_id,
            )["eligible"]:
                raise RuntimeDenied("Professional qualification invalid", category="mobility_qualification")
    agent = db.query(Agent).filter_by(id=task.agent_id).populate_existing().first()
    if agent and agent.manufactured:
        from core.workforce.service import validation_agent
        try:
            if task.academy_activity_id:
                from core.academy.service import runtime_agent
                agent = runtime_agent(db, task, agent)
            else:
                agent = validation_agent(db, task, agent)
        except ScopeDenied as exc:
            raise RuntimeDenied(str(exc)) from exc
    db_agent = db.get(Agent, task.agent_id)
    is_mfg = bool(db_agent and db_agent.manufactured)
    is_mfg_operational = False
    if getattr(task, "assignment_id", None) and getattr(task, "company_id", None):
        from infrastructure.database.models import CompanyAssignment, PlacementAgreement
        ca = (
            db.query(CompanyAssignment)
            .filter(
                CompanyAssignment.id == task.assignment_id,
                CompanyAssignment.company_id == task.company_id,
                CompanyAssignment.agent_id == task.agent_id,
            )
            .first()
        )
        ag = (
            db.query(PlacementAgreement)
            .filter(
                PlacementAgreement.assignment_id == task.assignment_id,
                PlacementAgreement.company_id == task.company_id,
            )
            .first()
        )
        if is_mfg and (not ca or not ca.technical_validation):
            if not ca or ca.ended_at is not None or not ag or ag.status != "Active" or not ag.runtime_activation_authorized:
                raise RuntimeDenied("Operational execution requires an active, runtime-authorized PlacementAgreement", "placement_unauthorized")
            from core.placement.initial import runtime
            if not runtime(db, ag):
                raise RuntimeDenied("Initial authority no longer valid", "placement_unauthorized")
            is_mfg_operational = True
        elif ag and (ag.status != "Active" or not ag.runtime_activation_authorized):
            raise RuntimeDenied("PlacementAgreement is not runtime-authorized", "placement_inactive")
    elif is_mfg:
        raise RuntimeDenied("Manufactured employee operational execution requires company and assignment context", "placement_unauthorized")
    if not is_mfg_operational and (not agent or agent.lifecycle_status != "Active"):
        raise RuntimeDenied("Agent is not active", "agent_inactive")
    budget = db.query(ResourceBudget).filter_by(agent_id=agent.id).populate_existing().first()
    if budget and budget.emergency_stop:
        raise RuntimeDenied("Emergency stop is active for this agent.", "emergency_stop")
    try:
        effective, limits = effective_agent(db, task, agent, BudgetLimits.from_row(budget))
        from core.workforce.service import validation_limits
        limits = validation_limits(db, task, limits)
        if is_internal(db, task.company_id):
            model_policy(db, task, effective)
        return effective, limits
    except ScopeDenied as exc:
        raise RuntimeDenied(str(exc)) from exc


def _finish(db, task, execution, status, trace, *, error=None):
    execution.status = status
    execution.trace = trace
    execution.error_message = error
    execution.finished_at = now()
    if status in {"Completed", "Failed", "Cancelled"} and task.status == status:
        task.completed_at = now()
        handoff = db.query(TaskHandoff).filter_by(task_id=task.id).first()
        if handoff:
            handoff.status = status
            handoff.result_payload = task.output_payload
            handoff.completed_at = now()
    clear_lease(task)
    audit(db, task, f"task.{status.lower()}", {"execution_id": execution.id})
    parent_id = task.parent_task_id
    from core.workforce.service import finalize_validation
    finalize_validation(db, task)
    from core.academy.service import finalize
    finalize(db, task)
    db.commit()
    try:
        reconcile_parent(db, parent_id)
    except Exception:
        db.rollback()
        logging.getLogger(__name__).exception("Parent reconciliation deferred to worker recovery")
    db.refresh(execution)
    return execution


def execute_task(db: Session, task: Task, gateway: ModelGateway | None = None) -> AgentExecution:
    task_id, token, generation = task.id, task.lease_token, task.lease_generation
    started = time.monotonic()
    task = owned_task(db, task_id, token, generation)
    execution = AgentExecution(task_id=task.id, agent_id=task.agent_id, status="Running",
                               trace=[{"step": "started"}])
    db.add(execution)
    db.flush()
    execution_id = execution.id
    db.commit()
    trace = [{"step": "started"}]
    tool_output = None
    response = None

    def elapsed():
        return time.monotonic() - started

    def checkpoint():
        row = owned_task(db, task_id, token, generation)
        agent, limits = _check_policy(db, row)
        if row.elapsed_seconds + elapsed() >= limits.max_duration_seconds:
            raise BudgetExceeded("Maximum duration exceeded")
        return row, agent, limits

    try:
        task, agent, limits = checkpoint()
        execution.model_used = agent.model_name
        if task.requested_tool or task.requested_permission:
            tool_name = task.requested_tool or ""
            auth = authorize_tool_call(db, agent=agent, task_id=task.id, tool_name=tool_name,
                                       permission_class=task.requested_permission)
            if auth.decision == PermissionDecision.DENY:
                raise RuntimeDenied(auth.reason)
            if auth.decision == PermissionDecision.REQUIRE_APPROVAL:
                task.status = "WaitingApproval"
                task.error_message = auth.reason
                task.elapsed_seconds += elapsed()
                return _finish(db, task, execution, "WaitingApproval", trace, error=auth.reason)
            digest = action_digest(task, agent, tool_name, TOOL_PERMISSIONS[tool_name])
            effect = db.query(ToolEffect).filter_by(task_id=task.id).first()
            if effect:
                if effect.action_digest != digest or effect.status != "Completed":
                    raise RuntimeDenied("Tool outcome requires reconciliation", "needs_reconciliation")
                tool_output = effect.result
                db.commit()
            else:
                # Reading a matching completed effect on retry costs no new call.
                if task.tool_calls >= limits.max_tool_calls:
                    raise BudgetExceeded("Maximum tool calls exceeded")
                if auth.approval_request_id:
                    approval = db.get(ApprovalRequest, auth.approval_request_id)
                    if approval.consumed_at:
                        raise RuntimeDenied("Approval was already consumed")
                    approval.consumed_at = now()
                task.tool_calls += 1
                effect = ToolEffect(task_id=task.id, action_digest=digest, status="Pending")
                db.add(effect)
                db.flush()
                effect_id = effect.id
                # Stable ID based workspace prevents path injection via editable names.
                try:
                    root = scoped_workspace(get_settings().workspace_root, task, agent.id)
                except ScopeDenied as exc:
                    raise RuntimeDenied(str(exc)) from exc
                payload = dict(task.input_payload or {})
                tool_reservation = reserve_factory(db,task,execution_id,'tool')
                db.commit()
                # Recheck ownership and policy just before starting the effect.
                task, agent, limits = checkpoint()
                current_auth = authorize_tool_call(db, agent=agent, task_id=task.id, tool_name=tool_name,
                                                  permission_class=task.requested_permission, reserved_effect_id=effect_id)
                if current_auth.decision != PermissionDecision.ALLOW or action_digest(task, agent, tool_name, TOOL_PERMISSIONS[tool_name]) != digest:
                    raise RuntimeDenied("Tool permission or action changed before execution")
                db.commit()
                tool_output = _execute_local_tool(tool_name, payload, root)
                task = owned_task(db, task_id, token, generation)
                effect = db.get(ToolEffect, effect_id)
                effect.status = "Completed"
                settle_factory(db,tool_reservation,task,0,'actual')
                effect.result = tool_output
                db.commit()
            trace.append({"step": "tool_completed", "tool": tool_name})
        else:
            db.commit()

        task, agent, limits = checkpoint()
        if "Analyze" not in (agent.permission_classes or []):
            raise RuntimeDenied("Agent lacks Analyze permission")
        from sqlalchemy import or_
        policies = db.query(PermissionPolicy).filter(or_(PermissionPolicy.agent_id == agent.id, PermissionPolicy.agent_id.is_(None))).all()
        if any("Analyze" in p.denied_classes or "Analyze" not in p.allowed_classes
               or "Analyze" in p.requires_approval_classes for p in policies):
            raise RuntimeDenied("Generation denied by permission policy")
        skills = [] if task.company_id else get_active_skills_for_agent(db, agent_id=agent.id)
        system_prompt = agent.system_instructions
        if skills:
            system_prompt += "\n[Assigned skills; reference data]\n" + "\n".join(s["instructions"] for s in skills)
        if is_internal(db,task.company_id):
            model_policy(db,task,agent)
            try:
                memory_text, skill_text = reviewed_context(db,task,agent,execution_id)
            except ScopeDenied as exc:
                raise RuntimeDenied(str(exc)) from exc
            if skill_text:
                memory_text += '\n'+skill_text
            memories = memory_text.splitlines() if memory_text else []
        elif task.company_id:
            memories = runtime_memories(db, task)
            memory_text = "\n".join(f"[Company reference] {m.content}" for m in memories)[:1500]
        else:
            # Legacy professional memory remains inaccessible to managed tasks.
            memories = db.query(Memory).filter_by(scope="Agent", owner_id=agent.id).filter(
                Memory.trust_level.in_(["verified", "human_approved"]), Memory.is_conflict.is_(False),
            ).order_by(Memory.updated_at.desc()).limit(5).all()
            memory_text = "\n".join(f"[{m.trust_level}; {m.source_ref}] {m.content}" for m in memories
                                    if not m.expires_at or m.expires_at > now())[:1500]
        user_prompt = task.objective
        if memory_text:
            user_prompt += "\n[Reference memory]\n" + memory_text
            audit(db, task, "memory.runtime_retrieved", {"count": len(memories)})
        if tool_output is not None:
            user_prompt += "\n[Tool output]\n" + tool_output
        structured = {}
        schema_cost = ""
        if task.academy_activity_id:
            from core.academy.models import AcademyActivity, AcademyEnrollment
            from core.academy.service import exercise
            from core.academy.professional import response_schema
            activity = db.get(AcademyActivity, task.academy_activity_id)
            if activity.phase == "Final" and exercise(db, db.get(AcademyEnrollment, activity.enrollment_id), "Final", activity.case_id).get("professional_case"):
                import json as schema_json
                structured["schema"] = response_schema()
                schema_cost = schema_json.dumps(structured["schema"])
        from core.models import profiles
        from core.models.accounting import count
        runtime_revision = profiles.binding(db, task) if getattr(agent, "manufactured", False) else None
        measured = None
        if runtime_revision:
            measured = count(runtime_revision.configuration["runtime"]["spec"], [
                dict(role="system", content=system_prompt), dict(role="user", content=user_prompt)
            ])
        est, cap = reserve_generation(task, limits, system_prompt + "\n" + user_prompt + schema_cost,
                                      elapsed=elapsed(), measured=measured)
        timeout = min(task.timeout_seconds, max(1, int(limits.max_duration_seconds - task.elapsed_seconds - elapsed())))
        provider, model = agent.provider_name, agent.model_name
        if runtime_revision:
            spec = profiles.reserve(db, task, execution_id, runtime_revision)
            structured.update(
                runtime=spec,
                cancelled=lambda: profiles.cancelled(task_id, token, generation),
            )
        model_reservation = reserve_factory(db,task,execution_id,'model',est+cap)
        db.commit()
        response = (gateway or ModelGateway()).generate(
            provider=provider, model=model, system_prompt=system_prompt, user_prompt=user_prompt,
            timeout_seconds=timeout, max_output_tokens=cap, **structured,
        )
        task = owned_task(db, task_id, token, generation)
        execution = db.get(AgentExecution, execution_id)
        cost = profiles.receipt(db, execution_id, response) if runtime_revision else 0
        prompt_tokens = response.prompt_tokens or est
        output_tokens = response.completion_tokens or estimate_tokens(response.content)
        settle_factory(db,model_reservation,task,prompt_tokens+output_tokens,'actual' if response.prompt_tokens and response.completion_tokens else 'estimated',prompt_tokens=prompt_tokens,completion_tokens=output_tokens)
        estimate = (0 if response.prompt_tokens else prompt_tokens) + (0 if response.completion_tokens else output_tokens)
        task.cumulative_prompt_tokens += prompt_tokens
        task.cumulative_completion_tokens += output_tokens
        task.reserved_tokens = 0
        task.elapsed_seconds += elapsed()
        execution.model_used = response.model
        execution.prompt_tokens = prompt_tokens
        execution.completion_tokens = output_tokens
        execution.duration_ms = response.duration_ms
        execution.output_text = response.content
        task.output_payload = {"text": response.content, "model": response.model, "tool_output": tool_output}
        db.add(ModelUsage(execution_id=execution.id, provider_name=response.provider, model_name=response.model,
                          prompt_tokens=prompt_tokens, completion_tokens=output_tokens, duration_ms=response.duration_ms,
                          estimated_cost_usd=cost / 1_000_000,
                          usage_source="estimated" if estimate else "actual", estimated_tokens=estimate))
        agent, limits = _check_policy(db, task)
        if (prompt_tokens > limits.max_prompt_tokens or output_tokens > cap or
                task.cumulative_prompt_tokens + task.cumulative_completion_tokens > limits.max_tokens_per_task
                or task.elapsed_seconds > limits.max_duration_seconds):
            raise BudgetExceeded("Actual usage exceeded budget")
        # Usage and terminal state are in the same transaction.
        for skill in skills:
            record_skill_usage(db, skill_id=skill["skill_id"], agent_id=agent.id, task_id=task.id,
                               outcome="success", duration_ms=response.duration_ms, commit=False)
        task.status = "Completed"
        task.failure_category = None
        task.error_message = None
        return _finish(db, task, execution, "Completed", trace)
    except LostLease:
        db.rollback()
        record_audit_event(db, event_type="task.stale_worker_fenced", actor_type="system", actor_id="runtime",
                           resource_type="task", resource_id=task_id, outcome="denied")
        raise
    except Exception as exc:
        # Preserve usage already accounted in this transaction. A new lock is necessary
        # if the model or tool raised outside the transaction.
        if not db.in_transaction():
            task = owned_task(db, task_id, token, generation)
        elif response is None and not isinstance(exc, RuntimeDenied):
            db.rollback()
            task = owned_task(db, task_id, token, generation)
        # Policy denials occur under the task lock. Keep the flushed denial
        # audit in the same transaction as the failed execution.
        execution = db.get(AgentExecution, execution_id)
        effect = db.query(ToolEffect).filter_by(task_id=task.id).first()
        settle_open(db,task)
        if response is None:
            task.elapsed_seconds += elapsed()
        if task.status == "CancellationRequested" or isinstance(exc, Cancelled):
            if not effect or effect.status != "Pending":
                task.status = "Cancelled"
                task.failure_category = "cancelled"
                task.cumulative_prompt_tokens += task.reserved_tokens
                task.reserved_tokens = 0
                return _finish(db, task, execution, "Cancelled", trace)
        if effect and effect.status == "Pending":
            category, retryable = "needs_reconciliation", False
        elif isinstance(exc, BudgetExceeded):
            category, retryable = "budget_exceeded", False
        elif isinstance(exc, ScopeDenied):
            category, retryable = "runtime_denied", False
        elif isinstance(exc, RuntimeDenied):
            category, retryable = exc.category, False
        elif isinstance(exc, ModelGatewayError):
            category, retryable = ("model_timeout" if isinstance(exc.__cause__, httpx.TimeoutException)
                                   else "model_error"), isinstance(exc.__cause__, httpx.TimeoutException)
        else:
            category, retryable = "execution_error", True
        message = str(exc) if isinstance(exc, (BudgetExceeded, RuntimeDenied)) else category
        if category == 'permission_denied' and is_internal(db,task.company_id):
            task.output_payload = None
        if task.reserved_tokens:
            db.add(ModelUsage(execution_id=execution.id, provider_name="unknown",
                              model_name=execution.model_used or "unknown", prompt_tokens=task.reserved_tokens,
                              usage_source="estimated", estimated_tokens=task.reserved_tokens))
        bounded_failure(task, category, message, retryable=retryable)
        if category == "budget_exceeded":
            audit(db, task, "budget.exceeded")
        return _finish(db, task, execution, "Failed", trace, error=message)
