"""Interactive HQ regression, called with an authenticated isolated lab page.

The operational harness supplies its disposable assignment ID. No credentials,
production URL or data are embedded here. This module is deliberately separate
from backend pytest collection: it requires an actual running web/API lab.
"""

from playwright.sync_api import expect


def exercise_form_preservation_and_cancel(page, assignment_id):
    page.get_by_role("button", name="Tasks and approvals", exact=True).click()
    form = page.locator("form").filter(
        has=page.get_by_role("heading", name="Neutral internal task", exact=True)
    )
    assignment = form.get_by_label("Assignment ID", exact=True)
    assignment.fill(assignment_id)
    # A real background reload used to replace the nested Form component and
    # erase an in-progress draft. Wait for the response that triggers that render.
    with page.expect_response(
        lambda r: r.url.endswith("/organization/units") and r.status == 200
    ):
        page.get_by_role("button", name="Refresh", exact=True).click()
    expect(assignment).to_have_value(assignment_id)
    form.get_by_label("Task title", exact=True).fill("UI cancel candidate")
    form.get_by_label("Objective", exact=True).fill("Neutral synthetic task")
    expect(assignment).to_have_value(assignment_id)
    with page.expect_response(
        lambda r: r.url.endswith("/factory/tasks")
        and r.request.method == "POST"
        and r.status == 201
    ):
        form.get_by_role("button", name="Save", exact=True).click()
    article = page.locator("article").filter(
        has=page.get_by_text("UI cancel candidate", exact=True)
    )
    expect(article).to_be_visible()
    article.get_by_role("button", name="Cancel", exact=True).click()
    expect(article.get_by_text("Cancelled", exact=True)).to_be_visible()


def exercise_management_forms(
    page, *, template_id, assignment_id, unit_id, destination_id, scope_id, password
):
    """Operate synthetic records only; the harness supplies disposable IDs/secret."""

    def tab(name):
        page.get_by_role("button", name=name, exact=True).click()

    def form(title):
        return page.locator("form").filter(
            has=page.get_by_role("heading", name=title, exact=True)
        )

    def fill(target, values):
        for label, value in values.items():
            target.get_by_label(label, exact=True).fill(value)

    def save(target, suffix, status=201, method="POST"):
        with page.expect_response(
            lambda r: r.url.endswith(suffix)
            and r.request.method == method
            and r.status == status
        ) as response:
            target.get_by_role("button", name="Save", exact=True).click()
        return response.value.json()

    page.get_by_label("Active unit", exact=True).select_option(unit_id)
    tab("Organization")
    target = form("Add organizational unit")
    fill(
        target,
        {
            "Kind department / team / position": "position",
            "Stable code": "ui-neutral-position",
            "Arabic name": "منصب محايد",
            "English name": "UI neutral position",
            "Purpose": "Synthetic acceptance",
        },
    )
    save(target, "/organization/units")
    article = page.locator("article").filter(
        has=page.get_by_text("UI neutral position", exact=True)
    )
    article.get_by_role("button", name="Archive", exact=True).click()
    expect(article.get_by_role("button", name="Reactivate", exact=True)).to_be_visible()
    article.get_by_role("button", name="Reactivate", exact=True).click()
    expect(article.get_by_role("button", name="Archive", exact=True)).to_be_visible()

    tab("Assignments")
    target = form("Assign internal employee version")
    fill(
        target,
        {
            "Agent template ID": template_id,
            "Professional role": "UI neutral role",
            "Decision reason": "Synthetic UI hire",
        },
    )
    hired = save(target, "/workforce/assignments")["id"]
    target = form("Move internal assignment")
    fill(
        target,
        {
            "Assignment ID": hired,
            "Destination unit ID": destination_id,
            "New role": "UI neutral moved role",
            "Decision reason": "Synthetic UI transfer",
        },
    )
    moved = save(target, "/" + hired + "/move", status=200)["id"]
    target = form("End assignment with a recorded reason")
    fill(
        target,
        {"Assignment ID": moved, "Termination reason": "Synthetic UI completion"},
    )
    save(target, "/" + moved + "/end", status=200)

    tab("Skills")
    target = form("Quarantined text skill import")
    fill(
        target,
        {
            "Title": "UI text-only skill",
            "Reference content": "UI_REVIEWED_TEXT_SKILL",
            "Source": "synthetic UI manifest",
        },
    )
    reference = save(target, "/skills/import")
    article = page.locator("article").filter(
        has=page.get_by_text("UI_REVIEWED_TEXT_SKILL", exact=True)
    )
    article.get_by_role("button", name="Approved", exact=True).click()
    expect(article.get_by_role("button", name="Revoked", exact=True)).to_be_visible()
    target = form("Grant approved skill revision")
    fill(
        target,
        {"Approved revision ID": reference["id"], "Assignment ID": assignment_id},
    )
    save(target, "/skills/grants")
    grant_article = (
        page.locator("article")
        .filter(has=page.get_by_text(reference["id"], exact=True))
        .filter(has=page.get_by_role("button", name="Revoke skill grant", exact=True))
    )
    grant_article.get_by_role("button", name="Revoke skill grant", exact=True).click()

    tab("Budgets")
    target = form("Unit resource limits")
    fill(
        target,
        {
            "Monthly UTC token limit": "40000",
            "Concurrency limit": "2",
            "Optional monthly tool limit": "100",
        },
    )
    save(target, "/resources/budgets", status=200, method="PUT")

    tab("Access")
    target = form("Operator account with no implicit grants")
    fill(
        target, {"Username": "b2-ui-created", "Independent account password": password}
    )
    account = save(target, "/access/accounts")
    target = form("Grant scoped role")
    fill(
        target, {"Operator account ID": account["id"], "Security role code": "operator"}
    )
    save(target, "/access/grants")
    grants = page.locator("section").filter(
        has=page.locator("code").filter(has_text="/access/grants")
    )
    article = (
        grants.locator("article")
        .filter(has=page.get_by_text(account["id"], exact=True))
        .first
    )
    article.get_by_role("button", name="Revoke grant", exact=True).click()

    page.get_by_label("Active unit", exact=True).select_option(scope_id)
    tab("Models")
    page.get_by_role("button", name="Disable policy", exact=True).click()
    expect(page.get_by_role("button", name="Enable policy", exact=True)).to_be_visible()
    page.get_by_role("button", name="Enable policy", exact=True).click()
    expect(
        page.get_by_role("button", name="Disable policy", exact=True)
    ).to_be_visible()
