"""Signed HTTP tests for separate order dates and actual service status."""

from pathlib import Path
import unittest
from urllib.parse import urlencode

from verify_backend import BASE, SALES
import verify_v20_order as fixture


TODAY = "2026-11-21"
RETURN_DAY = "2026-11-17"
OLD_RETURN = "截至11月17日退件的包裹到哪一步了"
CURRENT_RETURN = "现在退件的包裹到哪一步了"
CURRENT_REPLACEMENT = "现在补寄的新件运单走到哪一步了"


class SignedSnapshots(unittest.TestCase):
    model = None
    setUp = fixture.OrderScope.setUp
    db_fingerprints = fixture.OrderScope.db_fingerprints

    def request(self, text, token, order_id="CO-1010", **fields):
        return self.fixture.request(self.base, BASE + "/chat", {
            "question": text, "order_id": order_id, **fields,
        }, token=token)

    def ask(self, question, order_id="CO-1010", **fields):
        owner, other = (self.fixture.b, self.fixture.a) if order_id == "CO-1010" else (self.fixture.a, self.fixture.b)
        self.assertEqual(self.request(question, None, order_id, **fields)[0], 401)
        denied = self.request(question, other, order_id, **fields)
        self.assertEqual(denied[0], 404, denied)
        self.assertEqual(denied, self.request(question, other, "CO-9999", **fields))
        status, body = self.request(question, owner, order_id, **fields)
        self.assertEqual(status, 200, body)
        return body

    def verify_parcels(self, part, day, direction):
        code, body = self.fixture.request(
            self.base, BASE + "/orders/CO-1010?" + urlencode({"as_of": day}), token=self.fixture.b)
        self.assertEqual(code, 200, body)
        self.assertEqual(part["source"], {"kind": "customer_order", "id": "CO-1010", "as_of": day}, part)
        expected = [row for row in body["order"]["parcels"] if row["direction"] == direction]
        self.assertEqual(part["facts"]["parcels"], expected, part)

    def test_compare_same_return_parcel_at_different_times(self):
        before = self.db_fingerprints()
        for slices in ((OLD_RETURN, CURRENT_RETURN), (CURRENT_RETURN, OLD_RETURN)):
            with self.subTest(slices=slices):
                answer = self.ask("？再问，".join(slices) + "？")
                parts = answer["parts"]
                self.assertEqual([item["topic"] for item in parts], ["return_shipping", "return_shipping"], answer)
                self.assertEqual(answer["facts"], {}, answer)
                for part, ask in zip(parts, slices):
                    day = RETURN_DAY if ask == OLD_RETURN else TODAY
                    self.verify_parcels(part, day, "return")
                    expected = "仓库实收" if day == TODAY else "承运商记录妥投"
                    self.assertIn(expected, part["text"])
                    if day != TODAY:
                        self.assertNotIn("仓库实收", part["text"])
        self.assertEqual(self.db_fingerprints(), before)

    def test_different_logistics_directions_keep_own_times(self):
        before = self.db_fingerprints()
        eta = "现在补寄的新件运单预计什么时候能送到"
        for other in (CURRENT_REPLACEMENT, eta):
            with self.subTest(other=other):
                answer = self.ask(f"{OLD_RETURN}？另外，{other}？")
                old, new = answer["parts"]
                self.assertEqual([old["topic"], new["topic"]], ["return_shipping", "replacement_shipping"], answer)
                self.verify_parcels(old, RETURN_DAY, "return")
                self.verify_parcels(new, TODAY, "replacement")
                self.assertEqual("没有预计送达时间" in new["text"], other == eta)
                self.assertNotIn("预计送达", old["text"])
        self.assertEqual(self.db_fingerprints(), before)

    def test_current_service_record_is_not_applied_to_historical_ask(self):
        payload = {"order_id": "CO-1007", "line_id": "L1", "quantity": 1, "kind": "return",
                   "opened": False, "reason": "签名时间快照独立对照", "request_id": "v33-snapshot"}
        code, created = self.fixture.request(self.base, SALES, payload, token=self.fixture.a)
        self.assertEqual(code, 201, created)
        claim_id = created["claim"]["id"]
        service_status, current = self.fixture.request(
            self.base, BASE + "/orders/CO-1007/service", token=self.fixture.a)
        self.assertEqual(service_status, 200, current)
        claims_status, actual = self.fixture.request(self.base, f"{SALES}/{claim_id}", token=self.fixture.a)
        self.assertEqual(claims_status, 200, actual)
        before = self.db_fingerprints()
        current_claim = "现在L1的退货申请审核到了哪一步"
        past_claim = "截至11月11日L1的退货申请审核到了哪一步"
        past, present = self.ask(f"{past_claim}？另外，{current_claim}？", "CO-1007")["parts"]
        self.assertEqual([past["topic"], present["topic"]], ["after_sales", "after_sales"])
        self.assertEqual(past["source"]["as_of"], "2026-11-11")
        self.assertEqual(past["action"], "uncovered")
        self.assertNotIn("facts", past)
        self.assertEqual(present["facts"]["claims"], [actual["claim"]])
        self.assertEqual([item["id"] for item in present["facts"]["claims"]],
                         current["service"]["after_sales"]["application_ids"])
        historical, new = self.ask(f"{past_claim}？现在怎么重新发起退货申请？", "CO-1007")["parts"]
        self.assertEqual(historical, past)
        self.assertEqual(new["next_action"], {"kind": "after_sales_quote", "order_id": "CO-1007"}, new)
        self.assertNotIn("claims", new["facts"], new)
        self.assertEqual(self.db_fingerprints(), before)

    def test_global_date_must_agree_with_order_question(self):
        # A caller-confirmed envelope date still applies to the whole request.
        answer = self.ask(OLD_RETURN + "？", as_of=TODAY)
        self.assertEqual(answer["action"], "clarify", answer)
        self.assertEqual(answer["missing"], ["as_of"], answer)

    def test_two_explicit_dates_can_bind_with_a_separate_time_intro(self):
        before = self.db_fingerprints()
        answer = self.ask(OLD_RETURN + "？另外截至2026-11-18，退件的包裹到哪一步了？")
        old, new = answer["parts"]
        self.verify_parcels(old, RETURN_DAY, "return")
        self.verify_parcels(new, "2026-11-18", "return")
        self.assertEqual(self.db_fingerprints(), before)

    def test_description_of_an_earlier_event_does_not_override_now(self):
        answer = self.ask("11月17日寄回的那个退件运单现在到哪一步了？")
        self.verify_parcels(answer, TODAY, "return")

    def test_other_orders_stay_unreadable_even_when_multiple_dates_are_requested(self):
        question = OLD_RETURN + "？另外请核对截至11月18日 CO-1007 的原购运单到哪一步了？"
        denied = self.request(question, self.fixture.b)
        self.assertEqual(denied[0], 404, denied)
        self.assertEqual(denied, self.request(question.replace("CO-1007", "CO-9999"), self.fixture.b))


class OriginalModelSignedSnapshots(SignedSnapshots):
    model = Path(__file__).resolve().parent / "v5_models" / "field-router.json"


if __name__ == "__main__":
    unittest.main(verbosity=2)
