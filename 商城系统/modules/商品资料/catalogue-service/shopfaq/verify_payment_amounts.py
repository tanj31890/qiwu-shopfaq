"""Verify authorized amount scopes against demo order and refund ledger evidence."""

from pathlib import Path
import unittest

import verify_v26_signed_authority as signed
from verify_backend import BASE, OPERATIONS


class PaymentAmounts(unittest.TestCase):
    model = None
    setUp = signed.SignedAuthority.setUp
    send = signed.SignedAuthority.send
    check = signed.SignedAuthority.check
    db_fingerprints = signed.SignedAuthority.db_fingerprints
    seed_claim = signed.SignedAuthority.seed_claim

    def test_selected_line_group_uses_each_owned_line_once(self):
        before = self.db_fingerprints()
        group = {"line_ids": ["L1", "L2"], "line_totals_cents": {"L1": 13000, "L2": 3600},
                 "line_paid_cents": 16600, "amount_scope": "line_group"}
        for join in ("、", "以及", "，"):
            with self.subTest(join=join):
                self.check("CO-1010", f"L1{join}L2 两行当时的实付合计是多少元？",
                           [("payment", "answer", group, ["166.00"], [])])
        for question in ("L1 和 L99 两行合计实付多少元？", "L1 和 L2 分别每件实际付了多少元？"):
            with self.subTest(question=question):
                self.check("CO-1010", question, [("payment", "clarify", {}, ["商品行"], ["166.00"])])
        selected = {"line_ids": ["L1"], "line_totals_cents": {"L1": 13000}, "line_paid_cents": 13000,
                    "amount_scope": "line_group"}
        for excluded in ("L2 这行排除", "不过不要算 L2"):
            with self.subTest(excluded=excluded):
                self.check("CO-1010", f"请核对 L1 和 L2 的实付合计，{excluded}，是多少元？",
                           [("payment", "answer", selected, ["130.00"], ["166.00", "36.00"])])
        self.assertEqual(before, self.db_fingerprints())

    def test_net_amount_uses_only_posted_refunds_for_the_asked_order(self):
        claim_id = self.seed_claim()
        query = "按商城已记账的退款，这笔订单的净实付是多少元？"
        pending = {"amount_scope": "order_net", "gross_paid_cents": 9300, "mock_refunded_cents": 0,
                   "net_paid_cents": 9300}
        before = self.db_fingerprints()
        self.check("CO-1007", query, [("payment", "answer", pending, ["模拟账本", "93.00"], [])])
        self.assertEqual(before, self.db_fingerprints())
        revision = 1
        for action in ("approve", "receive", "complete"):
            status, transition = self.fixture.request(self.base, f"{OPERATIONS}/{claim_id}/transition", {
                "action": action, "expected_revision": revision, "request_id": f"v28-net-{action}",
                "note": "模拟退款账本复核",
            }, operator=True)
            self.assertEqual(status, 200, transition)
            revision = transition["claim"]["revision"]
        before = self.db_fingerprints()
        posted = dict(pending, mock_refunded_cents=4650, net_paid_cents=4650)
        self.check("CO-1007", query, [("payment", "answer", posted, ["46.50"], [])])
        endpoint = BASE + "/orders/CO-1007/service"
        status, detail = self.fixture.request(self.base, endpoint, token=self.fixture.a)
        self.assertEqual(status, 200, detail)
        ledger = detail["service"]["payment"]
        self.assertEqual((ledger["paid_cents"], ledger["mock_refunded_cents"], ledger["net_paid_cents"]),
                         (posted["gross_paid_cents"], posted["mock_refunded_cents"], posted["net_paid_cents"]))
        self.assertEqual(self.fixture.request(self.base, endpoint, token=self.fixture.b)[0], 404)
        line = dict(posted, amount_scope="line_net", line_ids=["L1"])
        self.check("CO-1007", "核对 L1 这一行的净实付是多少元？", [("payment", "answer", line, ["46.50"], [])])
        self.check("CO-1007", "L1 这一行，我只想查询净实付是多少元？",
                   [("payment", "answer", line, ["46.50"], [])])
        gross = {"amount_scope": "order", "paid_cents": 9300}
        self.check("CO-1007", "整笔订单当初实付多少元？再核对这笔订单净实付是多少元？",
                   [("payment", "answer", gross, ["93.00"], []), ("payment", "answer", posted, ["46.50"], [])])
        self.check("CO-1007", "实际银行卡扣款扣除已到账退款后，净实付是多少元？",
                   [("payment", "uncovered", {}, ["渠道", "账单"], ["46.50"])])
        self.check("CO-1007", query + "净实付先不查。整单当初实付多少元？",
                   [("payment", "answer", gross, ["93.00"], [])])
        self.check("CO-1007", "实际银行卡扣款扣除已到账退款后，净实付是多少元？"
                   "先不查了。还是查刚才取消的那项。",
                   [("payment", "uncovered", {}, ["渠道", "账单"], ["46.50"])])
        self.check("CO-1007", "假设以后又退了10元，这笔订单的净实付是多少元？",
                   [("payment", "uncovered", {}, ["尚未确认", "结算"], ["46.50", "36.50"])])
        self.check("CO-1007", "假设以后又退了10元，那我只想核对这笔订单的净实付是多少元？",
                   [("payment", "uncovered", {}, ["尚未确认", "结算"], ["46.50", "36.50"])])
        self.check("CO-1007", "按银行卡已到账的退款，我只想查询这笔订单净实付是多少元？",
                   [("payment", "uncovered", {}, ["渠道", "账单"], ["46.50"])])
        status, historical = self.fixture.request(self.base, BASE + "/chat", {
            "question": "这笔订单的净实付是多少元？", "order_id": "CO-1007", "as_of": "2026-11-11",
        }, token=self.fixture.a)
        self.assertEqual(status, 200, historical)
        self.assertEqual(historical["action"], "uncovered", historical)
        self.assertNotIn("facts", historical)
        self.assertEqual(before, self.db_fingerprints())


class OriginalModelPaymentAmounts(PaymentAmounts):
    model = Path(__file__).resolve().parent / "v5_models" / "field-router.json"


if __name__ == "__main__":
    unittest.main()
