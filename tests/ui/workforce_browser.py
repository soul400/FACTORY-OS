"""Isolated browser smoke against a freshly migrated, empty test database."""

import os
import secrets
from pathlib import Path
import httpx
from playwright.sync_api import sync_playwright


def exercise(web, api, secret, output):
    assert os.environ["APP_ENV"] == "test"
    account = dict(username="lab-owner", password=secrets.token_urlsafe(32))
    with httpx.Client(base_url=api, trust_env=False, timeout=30) as h:
        assert not h.get("/api/v1/auth/status").json()["configured"]
        assert h.get("/api/v1/workforce/model-lab").status_code == 401
        h.post(
            "/api/v1/auth/bootstrap", json=dict(account, bootstrap_secret=secret)
        ).raise_for_status()
        h.post("/api/v1/auth/login", json=account).raise_for_status()
        h.post(
            "/api/v2/factory/initialize",
            json=dict(token_limit=50000, concurrency_limit=3),
        ).raise_for_status()
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 1050})
        page.goto(web + "/workforce")
        page.locator("input[autocomplete=username]").fill(account["username"])
        page.locator("input[type=password]").fill(account["password"])
        page.locator("form button").press("Enter")
        page.locator("aside").first.wait_for()
        page.locator("select").first.locator("option").nth(1).wait_for(state="attached")
        page.locator("select").first.select_option(index=1)
        page.locator("select").nth(1).select_option(index=1)
        page.locator("input[name=business]").fill("Sports media")
        page.locator("input[name=departments]").fill("News, Analytics")
        page.locator("textarea").fill("Create a supervised sports reporting team.")
        for direction, button in [("rtl", "معاينة الخطة"), ("ltr", "Preview plan")]:
            page.locator("div[dir=" + direction + "] > aside").first.wait_for()
            page.get_by_role("button", name=button).wait_for()
            page.locator("select[name=runtime_id]").wait_for()
            assert page.get_by_text("lm_studio", exact=False).first.is_visible()
            picker = page.locator("select[name=selected_model]")
            picker.wait_for()
            assert picker.locator("option:disabled").count() == 5
            assert page.get_by_role("link", name="qwen3.5:9b", exact=True).is_visible()
            assert page.locator("select[name=runtime_id] option").count() == 1
            assert page.locator("input[name=task_cost]").count() == 1
            assert not page.locator("main [role=alert]").count()
            assert page.locator("select").first.input_value()
            assert page.locator("select").nth(1).input_value()
            page.screenshot(
                path=str(Path(output) / ("workforce-" + direction + ".png")),
                full_page=True,
            )
            page.locator("aside button").first.click()
        # Authenticated UI fixture only. The isolated API gate has its own DB test.
        preview = dict(
            id="token-preview",
            digest="d" * 64,
            body=dict(
                demand=dict(
                    company_id=page.locator("select").first.input_value(),
                    unit_id=page.locator("select").nth(1).input_value(),
                    tokens=50000,
                    count=1,
                    gpu_slots=1,
                    concurrency=1,
                    needs="Analysis",
                ),
                runtime=dict(
                    id="test-profile", spec=dict(model="qwen3.5:9b", version="f" * 64)
                ),
                model=dict(model_name="qwen2.5:3b"),
                roles=[],
                estimated_tokens=4096,
                planner_tokens=12,
            ),
        )
        blocked = dict(
            ok=False,
            balance=9000,
            error="Input limit / تجاوز الإدخال",
            rows=[
                dict(
                    case="pro-0",
                    input=3073,
                    output=1024,
                    context=4097,
                    error="Input limit / تجاوز الإدخال",
                )
            ],
        )
        page.route(
            "**/api/v1/workforce/plans", lambda route: route.fulfill(json=preview)
        )
        page.route(
            "**/api/v1/workforce/plans/token-preview",
            lambda route: route.fulfill(
                json=dict(plan=preview, slots=[], preflight=blocked)
            ),
        )
        page.get_by_role("button", name="معاينة الخطة").click()
        for title in ("فحص الرموز قبل الاعتماد", "Token preflight"):
            page.get_by_text(title, exact=False).wait_for(timeout=10000)
            section = page.locator('section[aria-live="polite"]').filter(
                has_text="pro-0"
            )
            assert "4097" in section.inner_text()
            parent = section.locator("..")
            parent.locator("input[minlength='5']").first.fill("owner review")
            assert parent.locator("button").first.is_disabled()
            page.locator("aside button").first.click()
        browser.close()
