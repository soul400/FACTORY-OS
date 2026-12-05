"""AI Product Foundry: 12-stage product lifecycle inside controlled sandboxed workspaces."""

from pathlib import Path
import re
import subprocess
from sqlalchemy.orm import Session

from core.config import get_settings
from core.models.gateway import ModelGateway
from core.observability.audit import record_audit_event
from core.permissions.engine import resolve_sandbox_path
from infrastructure.database.models import ProductProject, ProjectArtifact, ProjectRelease

FOUNDRY_STAGES = [
    "idea_intake",
    "requirements_discovery",
    "market_research",
    "prd_generation",
    "technical_architecture",
    "database_design",
    "ui_ux_spec",
    "development_planning",
    "implementation",
    "automated_testing",
    "security_review",
    "release_preparation",
]

_SAFE_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9\-_]{1,80}$")


def create_project(
    db: Session,
    *,
    slug: str,
    name: str,
    idea_summary: str,
) -> ProductProject:
    if not _SAFE_SLUG_RE.match(slug):
        raise ValueError("Slug must contain lowercase letters, numbers, '-' or '_' only (2-81 chars).")
    if db.query(ProductProject).filter(ProductProject.slug == slug).first():
        raise ValueError(f"Project slug '{slug}' already exists.")

    projects_root = get_settings().workspace_root / "projects"
    projects_root.mkdir(parents=True, exist_ok=True)
    ws_dir = resolve_sandbox_path(projects_root, slug)
    ws_dir.mkdir(parents=True, exist_ok=True)

    git_ok = False
    try:
        res = subprocess.run(
            ["git", "init"],
            cwd=str(ws_dir),
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        git_ok = res.returncode == 0
    except Exception:
        git_ok = False

    project = ProductProject(
        slug=slug,
        name=name,
        idea_summary=idea_summary,
        current_stage="idea_intake",
        workspace_path=str(ws_dir.resolve()),
        git_initialized=git_ok,
        status="Active",
    )
    db.add(project)
    db.flush()

    idea_file = resolve_sandbox_path(ws_dir, "docs/01_idea_intake.md")
    idea_file.parent.mkdir(parents=True, exist_ok=True)
    idea_content = f"# {name}\n\n## Idea Intake\n{idea_summary}\n"
    idea_file.write_text(idea_content, encoding="utf-8")

    artifact = ProjectArtifact(
        project_id=project.id,
        stage="idea_intake",
        artifact_type="markdown",
        title="Idea Intake Document",
        file_path="docs/01_idea_intake.md",
        content=idea_content,
    )
    db.add(artifact)
    db.commit()
    db.refresh(project)

    record_audit_event(
        db,
        event_type="foundry.project_created",
        actor_type="user",
        actor_id="operator",
        resource_type="product_project",
        resource_id=project.id,
        outcome="success",
        details={"slug": slug, "git_initialized": git_ok},
    )
    return project


def advance_project_stage(
    db: Session,
    *,
    project: ProductProject,
    stage: str,
    title: str,
    file_path: str,
    content: str | None = None,
    use_model: bool = False,
    model_name: str = "qwen2.5:3b",
) -> ProjectArtifact:
    if stage not in FOUNDRY_STAGES:
        raise ValueError(f"Invalid foundry stage '{stage}'.")

    ws_dir = Path(project.workspace_path)
    target = resolve_sandbox_path(ws_dir, file_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    final_content = content or ""
    if use_model and not final_content.strip():
        gw = ModelGateway()
        resp = gw.generate(
            provider="ollama",
            model=model_name,
            system_prompt="You are a concise software product architect. Produce structured markdown.",
            user_prompt=f"Project: {project.name}\nIdea: {project.idea_summary}\nGenerate concise content for stage '{stage}' ({title}).",
            timeout_seconds=60,
        )
        final_content = resp.content

    if not final_content.strip():
        final_content = f"# {title}\n\nStage: {stage}\nProject: {project.name}\n"

    target.write_text(final_content, encoding="utf-8")

    artifact = ProjectArtifact(
        project_id=project.id,
        stage=stage,
        artifact_type="markdown" if file_path.endswith(".md") else "code",
        title=title,
        file_path=file_path,
        content=final_content,
    )
    db.add(artifact)
    project.current_stage = stage
    db.commit()
    db.refresh(artifact)

    record_audit_event(
        db,
        event_type="foundry.stage_completed",
        actor_type="user",
        actor_id="operator",
        resource_type="product_project",
        resource_id=project.id,
        outcome="success",
        details={"stage": stage, "file_path": file_path},
    )
    return artifact


def prepare_release(
    db: Session,
    *,
    project: ProductProject,
    version: str,
    release_notes: str,
    test_evidence: str,
    security_status: str = "reviewed",
) -> ProjectRelease:
    rel = ProjectRelease(
        project_id=project.id,
        version=version,
        release_notes=release_notes,
        test_evidence=test_evidence,
        security_status=security_status,
        approval_status="Pending",
    )
    db.add(rel)
    project.current_stage = "release_preparation"
    db.commit()
    db.refresh(rel)

    record_audit_event(
        db,
        event_type="foundry.release_prepared",
        actor_type="user",
        actor_id="operator",
        resource_type="project_release",
        resource_id=rel.id,
        outcome="success",
        details={"project_id": project.id, "version": version},
    )
    return rel
