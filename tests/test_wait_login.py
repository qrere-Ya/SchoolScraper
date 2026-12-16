import asyncio
from src.core.scraper import wait_login_result, login_page_text

LABELS = "<label>驗證碼 Verification code</label>"


class FakePage:
    def __init__(self, htmls, url="https://x/STU1/Login.aspx", leave_after=None):
        self.htmls, self.url, self.i, self.leave_after = htmls, url, 0, leave_after

    async def get_content(self):
        h = self.htmls[min(self.i, len(self.htmls) - 1)]
        self.i += 1
        if self.leave_after is not None and self.i > self.leave_after:
            self.url = "https://x/STU1/Main.aspx"
        return h


def run(page, **k):
    return asyncio.run(wait_login_result(page, step=0.01, **k))


def test_waits_until_error_message_appears():
    """學校回應較慢：前幾次讀到的還是沒有訊息的登入頁，之後才出現驗證碼錯誤，不能判成原因不明。"""
    p = FakePage([LABELS, LABELS, LABELS + "※驗證碼輸入錯誤，請重新輸入！"])
    ok, kind, _ = run(p)
    assert (ok, kind) == (False, "captcha")


def test_credential_error_detected():
    ok, kind, _ = run(FakePage([LABELS + "登入帳號或密碼錯誤！"]))
    assert (ok, kind) == (False, "credential")


def test_success_when_url_leaves_login():
    ok, kind, _ = run(FakePage([LABELS], leave_after=2))
    assert ok


def test_unknown_after_timeout_keeps_last_html():
    ok, kind, html = run(FakePage([LABELS + "維護中"]), timeout=0.05)
    assert (ok, kind) == (False, "unknown") and "維護中" in login_page_text(html)
