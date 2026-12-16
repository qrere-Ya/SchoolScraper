import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.core import rules


@pytest.fixture(autouse=True)
def isolated_user_rules(tmp_path, monkeypatch):
    """手動覆蓋與抓取快取一律指到空的暫存資料夾，測試結果不受本機 src/rules/cache、manual 影響。"""
    monkeypatch.setattr(rules, "USER_RULES_DIR", str(tmp_path))
