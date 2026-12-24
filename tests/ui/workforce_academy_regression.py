"""Real-browser Academy regression used by the isolated Windows acceptance lab.

The caller owns the authenticated synthetic session and opens Training designer.
No credentials, model responses, answer banks or operational fixture data live here.
"""

from playwright.sync_api import expect


def assert_framework_draft_survives_refresh(page):
    form = page.locator("form").filter(
        has=page.get_by_role(
            "heading", name="Create competency framework revision", exact=True
        )
    )
    description = form.get_by_label("Competency description 1", exact=True)
    original = description.input_value()
    assert original
    with page.expect_response(
        lambda r: "/academy/definitions?" in r.url and r.request.method == "GET"
    ) as refreshed:
        page.get_by_role("button", name="Refresh Academy", exact=True).click()
    assert refreshed.value.status == 200
    expect(page.get_by_text("Refreshing…", exact=True)).to_have_count(0)
    expect(description).to_have_value(original)


def assert_saved_notice_follows_language(page):
    expect(
        page.get_by_text("Saved without rewriting previous evidence.", exact=True)
    ).to_be_visible()
    page.get_by_role("button", name="عربي", exact=True).click()
    expect(
        page.get_by_text("حُفظ السجل دون تغيير الأدلة السابقة.", exact=True)
    ).to_be_visible()
    expect(
        page.get_by_text("Saved without rewriting previous evidence.", exact=True)
    ).to_have_count(0)
    page.get_by_role("button", name="EN", exact=True).click()
    expect(
        page.get_by_text("Saved without rewriting previous evidence.", exact=True)
    ).to_be_visible()
