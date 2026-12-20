"""Isolated B5 browser scenario. Called with synthetic lab session via runpy."""

from playwright.sync_api import sync_playwright, expect
from sqlalchemy import text

expect.set_options(timeout=30000)


def snapshot():
    with engine.connect() as db:
        return [
            db.execute(text("select count(*) from " + name)).scalar()
            for name in (
                "agents",
                "company_assignments",
                "tasks",
                "factory_reservations",
                "model_usage",
            )
        ]


before = snapshot()
for name, role in [
    ("b5-review", "coord_reviewer"),
    ("b5-approve", "coord_approver"),
    ("b5-view", "coord_observer"),
]:
    user = post(f + "/access/accounts", dict(username=name, password=secret))
    post(f + "/access/grants", dict(user_id=user["id"], unit_id=unit, role=role))
with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True, args=["--no-proxy-server"])
    page = browser.new_page(viewport=dict(width=1500, height=1100))
    page.set_default_timeout(30000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    def click(label):
        page.get_by_role("button", name=label, exact=True).click()

    def login(name):
        page.goto("http://127.0.0.1:3015/factory-hq")
        if page.evaluate("localStorage.getItem('factory-lang')") != "en":
            expect(page.get_by_label("اسم المستخدم", exact=True)).to_be_visible()
            click("EN")
        page.get_by_label("Username", exact=True).fill(name)
        page.get_by_label("Password", exact=True).fill(secret)
        click("Sign in")
        page.get_by_label("Active unit", exact=True).select_option(unit)
        click("Management & coordination")
        expect(page.get_by_role("button", name="Reload", exact=True)).to_be_visible()

    def logout():
        click("Sign out")
        expect(page.get_by_label("Username", exact=True)).to_be_visible()

    def action(label):
        page.get_by_label("Decision reason or coordination update").fill(
            "Independent administrative decision"
        )
        with page.expect_response(
            lambda r: r.url.endswith("/events") and r.request.method == "POST"
        ) as response:
            click(label)
        assert response.value.status == 200
        expect(
            page.get_by_label("Decision reason or coordination update")
        ).to_have_count(0)

    login("b4-owner")
    click("Executive Plans")
    for key in [
        "title",
        "objective",
        "reason",
        "stage0",
        "role0",
        "duty0",
        "codes0",
        "output0",
        "check0",
    ]:
        page.locator('input[name="' + key + '"]').fill("Neutral " + key)
    click("Save draft")
    expect(page.get_by_role("button", name="Submit", exact=True)).to_be_visible()
    action("Submit")
    logout()
    for name, label in [("b5-review", "Review"), ("b5-approve", "Approve")]:
        login(name)
        click("Administrative Approvals")
        action(label)
        logout()
    login("b5-view")
    for lang, labels in [
        (
            "en",
            [
                "Executive Command Center",
                "Digital Teams",
                "Team Readiness",
                "Executive Plans",
                "Milestones and Deliverables",
                "Workflow Designer",
                "Coordination Center",
                "Risks and Blockers",
                "KPI Dashboard",
                "Administrative Approvals",
            ],
        ),
        (
            "ar",
            [
                "مركز القيادة التنفيذية",
                "الفرق الرقمية",
                "جاهزية الفريق",
                "الخطط التنفيذية",
                "المراحل والمخرجات",
                "مصمم سير العمل",
                "مركز التنسيق",
                "المخاطر والعوائق",
                "لوحة مؤشرات الأداء",
                "الاعتمادات الإدارية",
            ],
        ),
    ]:
        if lang == "ar":
            click("عربي")
        for label in labels:
            click(label)
            expect(page.get_by_role("heading", name=label, exact=True)).to_be_visible()
            expect(
                page.locator(
                    'section[dir="' + ("rtl" if lang == "ar" else "ltr") + '"]'
                )
            ).not_to_have_count(0)
            expect(
                page.get_by_role(
                    "button",
                    name="Save draft" if lang == "en" else "حفظ المسودة",
                    exact=True,
                )
            ).to_have_count(0)
        click(labels[3])
        expect(page.locator("article").filter(has_text="Neutral title")).to_have_count(
            1
        )
        page.screenshot(path=str(BASE / ("b5-" + lang + ".png")), full_page=True)
    assert not errors
    browser.close()
assert before == snapshot()
emit(
    "coordination_ui",
    languages=["ar", "en"],
    panels=10,
    accounts=4,
    execution_counts_unchanged=True,
)
