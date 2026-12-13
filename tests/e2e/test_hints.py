import re
from playwright.sync_api import Page, expect


def test_example(page: Page) -> None:
    page.goto("http://127.0.0.1:8000/")
    page.get_by_role("textbox", name="Логін").click()
    page.get_by_role("textbox", name="Логін").fill("test")
    page.get_by_role("textbox", name="Пароль").click()
    page.get_by_role("textbox", name="Пароль").fill("1qazxsw2")
    page.get_by_role("button", name="Увійти").click()
    page.get_by_role("button", name="▶ Почати / Наступна").click()
    page.get_by_role("button", name="Підказка").click()
    page.get_by_role("button", name="b1 біла фігура").click()
    page.get_by_role("button", name="c3").click()
    page.get_by_role("button", name="b1 біла фігура").click()
    page.get_by_role("button", name="Підказка").click()
    page.get_by_role("button", name="d2").click()
    expect(page.locator("#learningCurrentGrid")).to_contain_text("2")
