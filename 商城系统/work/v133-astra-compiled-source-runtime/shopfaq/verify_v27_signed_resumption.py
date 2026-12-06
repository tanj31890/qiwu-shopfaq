"""Verify same-turn reopening of one previously stated, authorized read."""

from pathlib import Path
import unittest

import verify_v26_signed_authority as signed


class SignedResumption(unittest.TestCase):
    model = None
    setUp = signed.SignedAuthority.setUp
    send = signed.SignedAuthority.send
    check = signed.SignedAuthority.check
    db_fingerprints = signed.SignedAuthority.db_fingerprints
    invoice = ("invoice", "uncovered", {}, ["开具"], ["可按店铺政策申请"])
    payment = ("payment", "answer", {"paid_cents": 16600, "amount_scope": "order"}, [], [])

    def test_explicit_resumption_restores_the_original_private_subquestion(self):
        before = self.db_fingerprints()
        opening = "帮我查一下电子发票的开具进度。"
        for suffix, expected in (
            ("开票先不查。还是查刚才取消的那项。", [self.invoice]),
            ("先不查了。麻烦恢复刚才取消的查询。", [self.invoice]),
            ("先不查了。把刚才取消的那个查询恢复。", [self.invoice]),
            ("开票先不查。整笔订单的实付总额是多少元？还是查询刚刚撤回的那一项。", [self.invoice, self.payment]),
            ("开票先不查。整笔订单的实付总额是多少元？", [self.payment]),
            ("开票先不查。不要恢复刚才取消的查询。整笔订单的实付总额是多少元？", [self.payment]),
            ("开票先不查。客服说‘恢复刚才取消的查询’。整笔订单的实付总额是多少元？", [self.payment]),
        ):
            with self.subTest(suffix=suffix):
                self.check("CO-1010", opening + suffix, expected)
        self.assertEqual(self.db_fingerprints(), before)


class OriginalModelSignedResumption(SignedResumption):
    model = Path(__file__).resolve().parent / "v5_models" / "field-router.json"


if __name__ == "__main__":
    unittest.main()
