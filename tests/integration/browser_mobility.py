"""Explicit browser gate. Build Next with NEXT_PUBLIC_API_URL=http://127.0.0.1:58566."""
from datetime import datetime, timedelta
import subprocess
import threading
import time
import pytest
import uvicorn
from playwright.sync_api import sync_playwright
from apps.api.main import app
from core.auth.service import hash_password
from infrastructure.database.models import CompanyMembership, User
from infrastructure.database.session import SessionLocal
from test_mobility_b66 import _setup_two_companies_and_employee, isolated_clients


@pytest.mark.parametrize("permanent", [False, True])
def test_authenticated_mobility(isolated_clients, permanent):
    ctx = _setup_two_companies_and_employee("browser-b66")
    with SessionLocal() as db:
        for name, company in [("source-review", ctx["comp_a_id"]), ("dest-review", ctx["comp_b_id"])]:
            user = User(username=name, display_name=name, role="operator", is_active=True,
                        password_hash=hash_password("GovPass123!"))
            db.add(user)
            db.flush()
            db.add(CompanyMembership(company_id=company, user_id=user.id, role="manager"))
        db.commit()

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=58566, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    web = subprocess.Popen(["node", "node_modules/next/dist/bin/next", "start", "-H", "127.0.0.1",
                            "-p", "3000"], cwd="apps/web")
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            root = "http://127.0.0.1:3000"
            for _ in range(100):
                if server.started and web.poll() is None:
                    try:
                        if pw.request.new_context().get(root + "/mobility").ok:
                            break
                    except Exception:
                        pass
                time.sleep(.2)
            assert server.started and web.poll() is None

            def open_view(name, company, arabic=False):
                page = browser.new_page()
                page.set_default_timeout(9000)
                assert page.request.post(root + "/api/v1/auth/login",
                                         data=dict(username=name, password="GovPass123!")).ok
                page.on("response", lambda r: print(r.status, r.url) if r.status >= 400 else None)
                page.goto(root + "/mobility")
                page.locator("main[dir=rtl]").wait_for()
                if not arabic:
                    page.get_by_text("English", exact=True).click()
                    page.locator("main[dir=ltr]").wait_for()
                page.locator("select").first.select_option(company)
                return page

            def click(page, label):
                page.get_by_role("button", name=label, exact=True).click()

            a, b = ctx["comp_a_id"], ctx["comp_b_id"]
            creator = open_view(ctx["mgr_username"], a, permanent)
            kind = "PermanentTransfer" if permanent else "TemporarySecondment"
            for index, value in enumerate([kind, ctx["emp_id"], b, ctx["unit_b_id"],
                                           ctx["binding"], ctx["cc_b_id"]], 1):
                creator.locator("select").nth(index).select_option(value)
            if not permanent:
                creator.get_by_label("End Date").fill((datetime.now()+timedelta(days=1)).isoformat(timespec="minutes"))
            click(creator, "تحقق من التأهيل" if permanent else "Check qualification")
            creator.get_by_text("مؤهل للمنصب" if permanent else "Qualified for this position").wait_for()
            click(creator, "نقل موظف" if permanent else "Second Employee")
            creator.get_by_text("PendingSourceApproval", exact=False).wait_for()
            source = open_view("source-review", a, True)
            click(source, "الموافقة على النقل")
            source.get_by_text("PendingDestinationApproval", exact=False).wait_for()
            dest = open_view("dest-review", b)
            click(dest, "Approve Destination")
            click(dest, "Execute")
            if permanent:
                dest.get_by_text("(Completed)", exact=False).wait_for()
                click(dest, "Mobility History")
                dest.locator("h3").wait_for()
                browser.close()
                return
            dest.get_by_text("InProgress", exact=False).wait_for()
            creator = open_view(ctx["mgr_username"], a)
            creator.get_by_label("Proposed Extension End").fill(
                (datetime.now()+timedelta(days=2)).isoformat(timespec="minutes"))
            click(creator, "Request Extension")
            creator.get_by_text("Action completed").wait_for()
            source = open_view("source-review", a, True)
            click(source, "طلبات التمديد")
            click(source, "موافقة المصدر")
            source.get_by_text("PendingDestinationApproval", exact=False).wait_for()
            click(dest, "Extensions")
            click(dest, "Approve Dest Ext")
            dest.get_by_text("Extension decision recorded").wait_for()
            click(dest, "Return Employee")
            dest.get_by_text("Returned", exact=False).wait_for()
            click(source, "سجل التنقلات")
            source.locator("h3").wait_for()
            browser.close()
    finally:
        server.should_exit = True
        thread.join(5)
        web.terminate()
        web.wait(10)
