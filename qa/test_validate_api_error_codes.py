#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""validate_api_error_codes.step_is_marked 單元測試（含必須失敗的案例）。"""
from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from validate_api_error_codes import step_is_marked


class StepIsMarkedTests(unittest.TestCase):
    def test_suggest_prefix_passes(self):
        self.assertTrue(step_is_marked("（建議）確認 HashKey／HashIV 與環境一致"))

    def test_official_prefix_passes(self):
        self.assertTrue(step_is_marked("（官方）請與商店連繫"))

    def test_official_trailing_tag_passes(self):
        self.assertTrue(step_is_marked("核對 CheckValue（官方備註）"))
        self.assertTrue(step_is_marked("請與商店連繫（官方訊息）"))
        self.assertTrue(step_is_marked("測試環境［模擬失敗］一律回傳此碼（官方附錄 1）"))

    def test_bare_official_word_in_middle_fails(self):
        """舊規則只要含「官方」就放行；新規則必須失敗。"""
        self.assertFalse(step_is_marked("依官方規則調整 MerchantOrderNo 格式後重送"))
        self.assertFalse(step_is_marked("請參考官方文件後重試"))
        self.assertFalse(step_is_marked("核對官方 CheckValue 組字與 HashKey／HashIV"))

    def test_extended_content_labeled_official_should_be_suggest(self):
        """站方延伸內容不得只靠句中「官方」或誤標官方標籤蒙混；此案例應改標（建議）。"""
        # 舊式：延伸內容卻掛「（官方訊息）」——資料層應改寫；此測試鎖定「無標籤」型失敗
        self.assertFalse(step_is_marked("若超過單筆上限，請與商店／藍新調整額度"))
        self.assertFalse(step_is_marked("核對 CheckValue 組字與 HashKey／HashIV"))

    def test_empty_fails(self):
        self.assertFalse(step_is_marked(""))
        self.assertFalse(step_is_marked("   "))


if __name__ == "__main__":
    unittest.main()
