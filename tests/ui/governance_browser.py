"""B5.1 interactive acceptance in the synthetic Windows harness only."""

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
    ("author", "catalog_owner"),
    ("peer", "catalog_reviewer"),
    ("reader", "catalog_reader"),
]:
    user = post(f + "/access/accounts", dict(username="gov-" + name, password=secret))
    post(f + "/access/grants", dict(user_id=user["id"], unit_id=unit, role=role))
with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True, args=["--no-proxy-server"])
    page = browser.new_page(viewport=dict(width=1480, height=1120))
    page.set_default_timeout(30000)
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
            click(tr("Competency governance", "حوكمة الكفاءات"))
            expect(
                page.get_by_role("button", name=tr("Refresh registry", "تحديث السجل"))
            ).to_be_visible()
            click(tr("Competency Frameworks", "أطر الكفاءات"))

        def logout():
            click(tr("Sign out", "تسجيل الخروج"))
            expect(
                page.get_by_label(tr("Username", "اسم المستخدم"), exact=True)
            ).to_be_visible()

        def record(version):
            return page.locator("article").filter(
                has_text=tr("Neutral EN", "إطار عربي") + " · v" + str(version)
            )

        def action(label, where=None):
            with page.expect_response(
                lambda r: "/governance/" in r.url and r.request.method == "POST"
            ) as out:
                click(label, where)
            assert out.value.status in (200, 201), (label, out.value.status)

        def decision(i, en, arabic, status):
            page.get_by_label(tr("Decision reason", "سبب القرار"), exact=True).fill(
                "Synthetic decision"
            )
            action(tr(en, arabic), record(i))
            expect(record(i).locator("h3")).to_contain_text(status)

        login("author")
        for k, v in dict(
            namespace="qa",
            code=tr("english", "arabic"),
            name_ar=tr("إطار إنجليزي", "إطار عربي"),
            name_en=tr("Neutral EN", "Neutral AR"),
            domain="Quality",
            description="Initial",
        ).items():
            page.locator('input[name="' + k + '"]').fill(v)
        action(tr("Save draft", "حفظ المسودة"))
        decision(1, "Submit", "إرسال للمراجعة", tr("PendingReview", "بانتظار المراجعة"))
        logout()
        login("peer")
        decision(1, "Reject", "رفض", tr("Rejected", "مرفوض"))
        logout()
        login("author")
        click(tr("Edit as new revision", "تعديل بإصدار جديد"), record(1))
        expect(page.locator('input[name="description"]')).to_have_value("Initial")
        page.locator('input[name="description"]').fill("Revised")
        action(tr("Save draft", "حفظ المسودة"))
        decision(2, "Submit", "إرسال للمراجعة", tr("PendingReview", "بانتظار المراجعة"))
        logout()
        login("peer")
        decision(2, "Approve", "اعتماد", tr("Approved", "معتمد"))
        decision(2, "Revoke", "سحب", tr("Revoked", "مسحوب"))
        logout()
        login("reader")
        expect(record(2).locator("h3")).to_contain_text(tr("Revoked", "مسحوب"))
        expect(page.locator("section form")).to_have_count(0)
        expect(
            page.locator('section[dir="' + tr("ltr", "rtl") + '"]')
        ).not_to_have_count(0)
        page.screenshot(
            path=str(BASE / tr("govern-en.png", "govern-ar.png")), full_page=True
        )
        logout()
        emit(
            "governance_browser",
            lang=tr("en", "ar"),
            roles=3,
            actions=["create", "submit", "reject", "edit", "approve", "revoke"],
        )
    assert not errors
    browser.close()
assert counts() == before
emit("governance_browser_complete", execution_unchanged=True)
