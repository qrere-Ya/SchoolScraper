from src.core.scraper import classify_login_failure as c


def test_captcha():
    assert c("<div>驗證碼錯誤，請重新輸入</div>") == "captcha"
    assert c("<span>驗證碼不正確</span>") == "captcha"


def test_credential():
    assert c("<div>帳號或密碼錯誤</div>") == "credential"
    assert c("<div>查無此帳號</div>") == "credential"


def test_captcha_takes_priority_when_both_words_present():
    assert c("<div>驗證碼錯誤 請輸入帳號密碼</div>") == "captcha"


def test_unknown():
    assert c("<div>歡迎登入</div>") == "unknown"
    assert c("") == "unknown"
