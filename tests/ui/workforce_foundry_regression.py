"""Operational Playwright helper; requires a synthetic HQ session and approved BP.

Called by the Windows acceptance lab, not an HTTP/build substitute. The caller
opens Employee builder, supplies a real employee ID and an explicit decision
reason. No account credentials or operational fixture data are stored here.
"""

from playwright.sync_api import expect


def exercise_revision_builder(page, employee_id):
    form = page.locator("form").filter(
        has=page.get_by_role("heading", name="Digital employee configuration", exact=True)
    )
    # The accessible name must stay exact regardless of the employee options.
    form.get_by_label("Target employee", exact=True).select_option(employee_id)
    mission = form.get_by_label("Professional mission", exact=True)
    mission.fill("Revised neutral mission from UI")
    page.get_by_role("button", name="Refresh foundry", exact=True).click()
    expect(page.get_by_text("Refreshing…", exact=True)).to_have_count(0)
    expect(mission).to_have_value("Revised neutral mission from UI")
    form.locator('[name="operation"]').select_option("create")
    with page.expect_response(
        lambda response: "/employees/" in response.url
        and response.url.endswith("/revisions")
        and response.request.method == "POST"
    ) as pending:
        form.get_by_role("button", name="Save", exact=True).click()
    assert pending.value.status == 201
    value = pending.value.json()
    assert value["state"] == "Draft" and value["previous_id"]
    return value
