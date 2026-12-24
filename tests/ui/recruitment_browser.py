"""B6.2 interactive acceptance in the synthetic Windows harness only."""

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


import runpy
from datetime import datetime, timezone, timedelta

runpy.run_path("tests/ui/talent_browser.py", init_globals=globals())
before = counts()
for name, role in [
    ("author", "recruitment_author"),
    ("peer", "recruitment_reviewer"),
    ("reader", "recruitment_auditor"),
    ("denied", "catalog_reader"),
]:
    user = post(f + "/access/accounts", dict(username="rec-" + name, password=secret))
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
                "rec-" + actor
            )
            page.get_by_label(tr("Password", "كلمة المرور"), exact=True).fill(secret)
            click(tr("Sign in", "دخول"))
            page.get_by_label(
                tr("Active unit", "الوحدة النشطة"), exact=True
            ).select_option(unit)
            bank = page.get_by_role(
                "button", name=tr("Recruitment", "الاستقطاب المهني"), exact=True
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

        area = page.get_by_test_id("recruitment")
        note = tr("Internal English request", "طلب استقطاب داخلي")

        def open_request(actor):
            login(actor)
            area.locator("article").filter(has_text=note).get_by_role("button").click()
            expect(area.get_by_test_id("request-state")).to_be_visible()

        def decision(en, arabic):
            area.locator("input[name=decision]").fill("Independent review for " + en)
            button = area.get_by_role("button", name=tr(en, arabic), exact=True)
            expect(button).to_be_enabled()
            with page.expect_response(
                lambda r: r.request.method == "POST" and r.url.endswith("/actions")
            ) as response:
                button.click()
            assert response.value.ok, response.value.status
            expect(area.locator("[role=status]")).to_have_count(0)
            expect(area.get_by_test_id("request-state")).to_be_visible()

        login("author")
        click(tr("New request", "طلب جديد"), area)
        for key, value in dict(
            blueprint=bp["id"],
            programs=program["id"],
            expires=(datetime.now() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M"),
            reason=note,
        ).items():
            area.locator("[name=" + key + "]").fill(value)
        click(tr("Save draft", "حفظ المسودة"), area)
        decision("Submit", "إرسال للمراجعة")
        logout()
        open_request("peer")
        decision("Approve", "اعتماد الطلب")
        logout()
        open_request("author")
        decision("Match", "إجراء المطابقة")
        cards = area.get_by_test_id("candidate")
        expect(cards).to_have_count(2)
        expect(
            area.get_by_text(
                tr("Insufficient Evidence", "أدلة غير كافية"), exact=False
            ).first
        ).to_be_visible()
        for i in range(2):
            cards.nth(i).get_by_role("checkbox").check()
        with page.expect_response(
            lambda r: "/results?" in r.url and r.url.count("profiles=") == 2
        ) as comparison:
            click(tr("Compare selected", "مقارنة المحددين"), area)
        assert comparison.value.ok
        compared = comparison.value.json()
        assert compared["complete"] and len(compared["items"]) == 2
        assert sorted(m["eligible"] for m in compared["items"]) == [False, True]
        expect(area.locator("[role=status]")).to_have_count(0)
        expect(area.get_by_role("checkbox")).to_have_count(0)
        expect(
            area.get_by_role("button", name=tr("Show ranking", "عرض الترتيب"))
        ).to_be_visible()
        expect(cards).to_have_count(2)
        page.screenshot(
            path=str(BASE / tr("recruitment-en.png", "recruitment-ar.png")),
            full_page=True,
        )
        decision("Add", "إضافة للقائمة")
        decision("Remove", "إزالة من القائمة")
        decision("Add", "إضافة للقائمة")
        decision("Review", "طلب مراجعة الترشيح")
        logout()
        open_request("peer")
        decision("Recommend", "اعتماد الترشيح")
        logout()
        open_request("author")
        decision("Close", "إغلاق الطلب")
        logout()
        open_request("reader")
        area.locator("summary").click()
        expect(
            area.get_by_text("Independent review for Recommend", exact=False)
        ).to_be_visible()
        expect(area.locator("input[name=decision]")).to_have_count(0)
        logout()
        login("denied")
        logout()
        emit(
            "recruitment_browser", lang=tr("en", "ar"), roles=4, compared=2, closed=True
        )
    assert not errors
    browser.close()
assert counts() == before
emit("recruitment_complete", execution_unchanged=True)
