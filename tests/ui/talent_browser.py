"""B6.1 interactive acceptance in the synthetic Windows harness only."""

from playwright.sync_api import sync_playwright, expect
from sqlalchemy import text

expect.set_options(timeout=30000)


def counts():
    with engine.connect() as db:
        return [
            db.scalar(text("select count(*) from " + t))
            for t in (
                "tasks",
                "agents",
                "company_assignments",
                "factory_reservations",
                "model_usage",
            )
        ]


before = counts()
for name, role in [
    ("author", "talent_author"),
    ("peer", "talent_reviewer"),
    ("reader", "talent_reader"),
    ("denied", "catalog_reader"),
]:
    user = post(f + "/access/accounts", dict(username="gov-" + name, password=secret))
    post(f + "/access/grants", dict(user_id=user["id"], unit_id=unit, role=role))
with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True, args=["--no-proxy-server"])
    page = browser.new_page(viewport=dict(width=1480, height=1120))
    page.set_default_timeout(30000)
    page.on("dialog", lambda dialog: dialog.accept())
    errors = []
    page.on("pageerror", lambda msg: errors.append(str(msg)))

    def click(label, where=None):
        (where or page).get_by_role("button", name=label, exact=True).click()

    for ar in [False, True]:

        def tr(en, arabic):
            return arabic if ar else en

        def login(actor):
            page.goto("http://127.0.0.1:3016/factory-hq")
            current = page.evaluate("localStorage.getItem('factory-lang')") != "en"
            expect(
                page.get_by_label("اسم المستخدم" if current else "Username", exact=True)
            ).to_be_visible()
            if current != ar:
                click("عربي" if ar else "EN")
            page.get_by_label(tr("Username", "اسم المستخدم"), exact=True).fill(
                "gov-" + actor
            )
            page.get_by_label(tr("Password", "كلمة المرور"), exact=True).fill(secret)
            click(tr("Sign in", "دخول"))
            page.get_by_label(
                tr("Active unit", "الوحدة النشطة"), exact=True
            ).select_option(unit)
            bank = page.get_by_role(
                "button", name=tr("Talent Bank", "بنك المواهب"), exact=True
            )
            if actor == "denied":
                expect(
                    page.get_by_role(
                        "button",
                        name=tr("Competency governance", "حوكمة الكفاءات"),
                        exact=True,
                    )
                ).to_be_visible()
                expect(bank).to_have_count(0)
                return
            bank.click()
            expect(
                page.locator("section").get_by_role(
                    "button", name=tr("Search", "بحث"), exact=True
                )
            ).to_be_enabled()

        def logout():
            click(tr("Sign out", "تسجيل الخروج"))
            expect(
                page.get_by_label(tr("Username", "اسم المستخدم"), exact=True)
            ).to_be_visible()

        section = (
            page.locator('section[dir="' + tr("ltr", "rtl") + '"]')
            .filter(
                has=page.get_by_role(
                    "heading", name=tr("Talent Bank", "بنك المواهب"), exact=True
                )
            )
            .last
        )
        name = tr("Synthetic specialist", "متخصص اصطناعي")

        def inspect_profile():
            click(
                tr("Open profile", "فتح الملف"),
                section.locator("article").filter(has_text=name).first,
            )

        def action(en, arabic):
            button = section.get_by_role("button", name=tr(en, arabic), exact=True)
            button.locator("..").locator("input[name=reason]").fill(
                "Independent review"
            )
            with page.expect_response(
                lambda r: r.request.method == "POST" and "/talent/" in r.url
            ) as res:
                button.click()
            assert res.value.ok, res.value.status
            expect(
                section.get_by_role("button", name=tr("Search", "بحث"), exact=True)
            ).to_be_enabled()

        login("author")
        click(tr("Job library", "مكتبة الوظائف"), section)
        expect(section.locator("article").first).to_be_visible()
        click(tr("New profile", "ملف جديد"), section)
        for key, value in dict(
            revision_id=employees[int(ar)]["revision"]["id"],
            display_name=name,
            headline="Neutral public heading",
            summary="Initial public description",
        ).items():
            section.locator("input[name=" + key + "]").fill(value)
        if not ar and "certificate" in globals():
            section.locator("input[name=certificates]").fill(certificate["id"])
        click(tr("Save draft", "حفظ المسودة"), section)
        inspect_profile()
        action("Submit", "إرسال للمراجعة")
        logout()
        login("peer")
        click(tr("Review queue", "قائمة المراجعة"), section)
        inspect_profile()
        action("Reject", "رفض")
        logout()
        login("author")
        inspect_profile()
        section.locator("summary").click()
        section.locator("input[name=summary]").fill("Revised public description")
        click(tr("Save draft", "حفظ المسودة"), section)
        inspect_profile()
        action("Submit", "إرسال للمراجعة")
        logout()
        login("peer")
        inspect_profile()
        action("Publish", "نشر")
        logout()
        login("reader")
        section.locator("input[name=q]").fill(name)
        click(tr("Search", "بحث"), section)
        inspect_profile()
        expect(
            section.get_by_text("Revised public description", exact=False)
        ).to_be_visible()
        expect(section.locator("article form")).to_have_count(0)
        expect(
            section.get_by_text(tr("Certification history", "سجل الشهادات"), exact=True)
        ).to_be_visible()
        if not ar and "certificate" in globals():
            expect(section.locator("article")).to_contain_text("Qualified")
            expect(section.locator("article")).to_contain_text(certificate["id"])
        page.screenshot(
            path=str(BASE / tr("talent-en.png", "talent-ar.png")), full_page=True
        )
        logout()
        login("denied")
        logout()
        emit(
            "talent_browser",
            lang=tr("en", "ar"),
            roles=4,
            actions=["create", "submit", "reject", "edit", "publish", "search", "deny"],
        )
    assert not errors
    browser.close()
assert counts() == before
emit("talent_browser_complete", execution_unchanged=True)
