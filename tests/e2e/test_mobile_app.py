import os
from pathlib import Path

import pytest

playwright = pytest.importorskip("playwright.sync_api")
Page = playwright.Page
expect = playwright.expect

pytestmark = pytest.mark.e2e


@pytest.fixture(autouse=True)
def require_e2e_url():
    if not os.getenv("E2E_BASE_URL"):
        pytest.skip("需要运行中的应用并设置 E2E_BASE_URL")
    Path("test-results").mkdir(exist_ok=True)


def test_mobile_login_and_scanner_modes(page: Page):
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(os.environ["E2E_BASE_URL"])
    expect(page.get_by_role("heading", name="店员登录")).to_be_visible()
    page.screenshot(path="test-results/mobile-login.png", full_page=True)

    page.get_by_placeholder("用户名").fill("admin")
    page.get_by_placeholder("密码").fill("password123")
    page.get_by_role("button", name="登录").click()
    expect(page.get_by_role("heading", name="请选择操作")).to_be_visible()
    page.screenshot(path="test-results/mobile-home.png", full_page=True)

    page.get_by_role("button", name="📦连续入库").click()
    expect(page.locator("#mode-title")).to_contain_text("连续入库")
    expect(page.locator("#ready")).to_have_text("扫码枪已就绪")
    page.screenshot(path="test-results/mobile-inbound.png", full_page=True)

    page.get_by_role("button", name="退出扫码").click()
    page.get_by_role("button", name="💰连续出库").click()
    expect(page.locator("#mode-title")).to_contain_text("连续出库")
    page.screenshot(path="test-results/mobile-outbound.png", full_page=True)


def test_minimum_supported_width(page: Page):
    page.set_viewport_size({"width": 320, "height": 800})
    page.goto(os.environ["E2E_BASE_URL"])
    expect(page.locator("main")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    page.screenshot(path="test-results/mobile-320px.png", full_page=True)
