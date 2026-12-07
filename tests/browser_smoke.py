"""Optional real-browser check. Run: python tests/browser_smoke.py

Requires pip install '.[ui]' and a Chromium browser (Chrome, or playwright install chromium).
Starts isolated servers and databases; never modifies .env or your transactions.
"""

import json
import os
import secrets
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://localhost:18200"
SHOP = "http://localhost:13000"


def ready(url, process):
    for _ in range(100):
        if process.poll() is not None:
            raise RuntimeError("Test server exited; see artifacts/browser-server.log")
        try:
            if httpx.get(url, timeout=1).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.1)
    raise RuntimeError("Server did not become ready")


def main():
    artifacts = ROOT / "artifacts"
    screenshots = ROOT / "docs" / "screenshots"
    artifacts.mkdir(exist_ok=True)
    screenshots.mkdir(parents=True, exist_ok=True)
    processes = []
    errors = []
    with (
        tempfile.TemporaryDirectory(prefix="ipgs-browser-") as temporary,
        (artifacts / "browser-server.log").open("w", encoding="utf-8") as log,
    ):
        env = {
            **os.environ,
            "APP_ENV": "test",
            "MODE": "test",
            "BASE_URL": BASE,
            "MERCHANT_API_KEY": secrets.token_urlsafe(32),
            "ADMIN_API_KEY": secrets.token_urlsafe(32),
            "DATABASE_URL": f"sqlite+aiosqlite:///{Path(temporary).as_posix()}/gateway.db",
        }

        def start(module, port, environment):
            process = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", module, "--host", "127.0.0.1", "--port", str(port)],
                cwd=ROOT,
                env=environment,
                stdout=log,
                stderr=log,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
            processes.append(process)
            return process

        try:
            ready(BASE + "/health", start("ipgs.main:app", 18200, env))
            with sync_playwright() as playwright:
                try:
                    browser = playwright.chromium.launch(channel="chrome", headless=True)
                except Exception:
                    browser = playwright.chromium.launch(headless=True)
                context = browser.new_context(viewport={"width": 1440, "height": 1050}, device_scale_factor=1)
                page = context.new_page()
                context.on("page", lambda p: p.on("pageerror", lambda e: errors.append(str(e))))
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto(BASE)
                page.evaluate("document.fonts.ready")
                assert page.locator("body").evaluate("e => e.scrollWidth <= window.innerWidth")
                page.screenshot(path=str(screenshots / "dashboard.jpg"), type="jpeg", quality=60)
                page.get_by_role("tab", name="ساخت پذیرنده").click()
                page.locator("#admin-key").fill(env["ADMIN_API_KEY"])
                page.locator("#merchant-name").fill("فروشگاه آزمایشی سپید")
                page.locator("#callbacks").fill(SHOP + "/callback")
                page.get_by_role("button", name="ساخت پذیرنده و دریافت کلید").click()
                page.locator("#new-credentials").wait_for(state="visible")
                merchant = page.locator("#issued-id").inner_text()
                key = page.locator("#issued-key").inner_text()
                assert page.locator("#admin-key").input_value() == ""
                page.get_by_role("button", name="استفاده در تست پرداخت").click()
                page.get_by_role("button", name="ساخت لینک پرداخت آزمایشی").click()
                page.get_by_role("link", name="ورود به درگاه").wait_for()
                with page.expect_popup() as popup:
                    page.get_by_role("link", name="ورود به درگاه").click()
                checkout = popup.value
                checkout.wait_for_load_state()
                checkout.evaluate("document.fonts.ready")
                assert checkout.locator("body").evaluate("e => e.scrollWidth <= window.innerWidth")
                checkout.screenshot(path=str(screenshots / "checkout.jpg"), type="jpeg", quality=60)
                checkout.set_viewport_size({"width": 390, "height": 844})
                assert checkout.locator("body").evaluate("e => e.scrollWidth <= window.innerWidth")
                checkout.screenshot(
                    path=str(screenshots / "checkout-mobile.jpg"), type="jpeg", quality=60, full_page=True
                )
                checkout.get_by_role("button", name="✓ پرداخت موفق").click()
                checkout.wait_for_url(BASE + "/demo/callback?**")
                page.get_by_role("button", name="به‌روزرسانی").click()
                page.locator(".status.paid").wait_for()
                page.get_by_role("button", name="تأیید", exact=True).click()
                expect(page.locator("#response")).to_contain_text('"verified_at"')
                result = json.loads(page.locator("#response").inner_text())
                assert result["code"] == 100 and result["is_paid"]
                page.on("dialog", lambda dialog: dialog.accept())
                page.get_by_role("button", name="بازگشت وجه", exact=True).click()
                page.locator(".status.refunded").wait_for()
                assert page.evaluate("localStorage.length + sessionStorage.length") == 0
                mobile = context.new_page()
                mobile.set_viewport_size({"width": 390, "height": 844})
                mobile.goto(BASE)
                mobile.evaluate("document.fonts.ready")
                assert mobile.locator("body").evaluate("e => e.scrollWidth <= window.innerWidth")
                mobile.screenshot(
                    path=str(screenshots / "dashboard-mobile.jpg"), type="jpeg", quality=60, full_page=True
                )
                # A separate merchant app uses only the HTTP contract, including replay protection.
                shop_env = {
                    **env,
                    "DEMO_MERCHANT_ID": merchant,
                    "DEMO_API_KEY": key,
                    "DEMO_GATEWAY_URL": BASE,
                    "DEMO_CALLBACK_URL": SHOP + "/callback",
                    "DEMO_DATABASE": str(Path(temporary) / "shop.db"),
                }
                ready(SHOP, start("examples.merchant_app:app", 13000, shop_env))
                shop = context.new_page()
                shop.goto(SHOP)
                shop.get_by_role("button", name="پرداخت آزمایشی").click()
                shop.wait_for_url(BASE + "/checkout/**")
                shop.get_by_role("button", name="✓ پرداخت موفق").click()
                shop.wait_for_url(SHOP + "/callback?**")
                assert "پرداخت تأیید شد" in shop.content()
                shop.reload()
                assert "قبلاً تأیید شده" in shop.content()
                shop.goto(SHOP)
                shop.get_by_role("button", name="پرداخت آزمایشی").click()
                shop.wait_for_url(BASE + "/checkout/**")
                authority = shop.url.rsplit("/", 1)[-1]
                fault = httpx.post(
                    BASE + "/api/v1/scenarios",
                    headers={"X-Admin-Key": env["ADMIN_API_KEY"]},
                    json={"scenario_name": "corrupt_amount", "target_authority": authority},
                )
                assert fault.status_code == 200
                shop.get_by_role("button", name="✓ پرداخت موفق").click()
                shop.wait_for_url(SHOP + "/callback?**")
                assert "پرداخت تأیید نشد" in shop.content()
                httpx.delete(
                    BASE + "/api/v1/scenarios", headers={"X-Admin-Key": env["ADMIN_API_KEY"]}
                ).raise_for_status()
                shop.reload()
                assert "پرداخت تأیید شد" in shop.content()
                assert not errors, errors
                browser.close()
            for screenshot in screenshots.glob("*.jpg"):
                assert screenshot.stat().st_size < 100000, f"Screenshot exceeds 100 KB: {screenshot}"
            print(
                "Browser passed: provisioning, checkout, verify, refund, desktop/mobile, merchant callback/replay, corrupt receipt rejection/recovery, no JS errors."
            )
        finally:
            for process in reversed(processes):
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


if __name__ == "__main__":
    main()
