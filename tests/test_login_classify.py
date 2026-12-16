from src.core.scraper import classify_login_failure as c

# 登入頁本身一直有的欄位標籤（真實頁面也有）：不能因為標籤就誤判
LABELS = "<label>帳號 User ID</label><label>密碼 Password</label><label>驗證碼 Verification code</label>"


def test_real_captcha_message():
    assert c(LABELS + "<span>※驗證碼輸入錯誤，請重新輸入！<br>Verification code incorrect.</span>") == "captcha"


def test_real_credential_message_not_confused_by_captcha_label():
    assert c(LABELS + "<span>登入帳號或密碼錯誤！</span>") == "credential"


def test_credential_wins_if_both_appear():
    assert c(LABELS + "登入帳號或密碼錯誤！ 驗證碼輸入錯誤") == "credential"


def test_fresh_login_page_is_unknown():
    assert c(LABELS + "<div>臺北校務系統</div>") == "unknown"
    assert c("") == "unknown"


def test_english_messages():
    assert c(LABELS + "Verification code incorrect.") == "captcha"
