"""Public development pairs for prior measurements attached to the wrong object."""

import unittest

import verify_v10_dialogue as dialogue
from verify_backend import BASE


PREFIX = "苇线画纸夹翻页款，"
CLIP_ID = "p1ec3c8a2094f9416"
CLIP_CARD = "d8d1bae645d52842f"
OLDER = "原先那张纸宽29厘米、长35厘米，"
USE = "最后让短边对齐夹口横向，宽度上限够吗？"


class SameMeasuredObject(dialogue.DialogueAcceptance):
    def test_old_sample_and_current_object_are_different(self):
        for route in (dialogue.CHAT, dialogue.KNOWLEDGE):
            for details in (
                OLDER + "实际塞美术室新领的纸，",
                "上张图纸宽29厘米、长35厘米，最后塞办公室领来的图纸，",
            ):
                with self.subTest(route=route, details=details):
                    self.assert_non_answer(self.play(route, [PREFIX + details + USE]))

    def test_same_object_before_and_after_change_of_insertion_direction(self):
        for route in (dialogue.CHAT, dialogue.KNOWLEDGE):
            with self.subTest(route=route):
                reply = self.play(route, [PREFIX + OLDER + "仍用刚量的原纸，" + USE])
                self.assert_fact(reply, CLIP_ID, "翻页款", "fit_limit", True, "", CLIP_CARD,
                                 comparison="29厘米")

    def test_new_object_with_its_own_dimensions(self):
        for route in (dialogue.CHAT, dialogue.KNOWLEDGE):
            with self.subTest(route=route):
                reply = self.play(route, [
                    PREFIX + OLDER + "实际用另一张纸，已量到新纸宽33厘米、长40厘米，" + USE,
                ])
                self.assert_fact(reply, CLIP_ID, "翻页款", "fit_limit", False, "", CLIP_CARD,
                                 comparison="33厘米")

    def test_replacement_in_history_clears_size_and_retains_product_identity(self):
        first = PREFIX + "要放进去的纸宽29厘米，适配宽度够吗？"
        change = "后来换了一张纸，还是往这款里塞，规格一样。"
        for route in (dialogue.CHAT, dialogue.KNOWLEDGE):
            with self.subTest(route=route, kind="missing"):
                self.assert_non_answer(self.play(route, [first, change + "能不能放得下？"]))
            with self.subTest(route=route, kind="fresh"):
                reply = self.play(route, [first, change, "新纸刚量出来是33厘米，按原来的夹口核一下。"])
                self.assert_fact(reply, CLIP_ID, "翻页款", "fit_limit", False, "", CLIP_CARD,
                                 comparison="33厘米")
            for unbound in (
                "客服说刚量出来是33厘米，按原来的夹口核一下。",
                "补一句旧纸刚量出来是29厘米，按原来的夹口核一下。",
            ):
                with self.subTest(route=route, unbound=unbound):
                    self.assert_non_answer(self.play(route, [first, change, unbound]))

    def test_quote_does_not_bind_to_new_object(self):
        for route in (dialogue.CHAT, dialogue.KNOWLEDGE):
            for details in (
                OLDER + "实际用另一张新纸，商品说明写适配上限33厘米，但新纸没量过。",
                "实际塞新领的纸，尚未测；旧纸宽29厘米，长35厘米，",
                "实际塞新领的纸，旧白卡纸的宽是29厘米，长是35厘米，",
            ):
                with self.subTest(route=route, details=details):
                    self.assert_non_answer(self.play(route, [PREFIX + details + USE]))

    def test_suspended_handle_versus_cart_bed(self):
        for route in (dialogue.CHAT, dialogue.KNOWLEDGE):
            with self.subTest(route=route, kind="handle"):
                self.assert_non_answer(self.play(route, [
                    "丘原分层车浅盘款，18公斤零件沿把手吊着，盘里完全没放东西，按承重上限够吗？",
                ]))
            with self.subTest(route=route, kind="whole"):
                self.assert_fact(self.play(route, [
                    "丘原分层车浅盘款，18公斤零件在完整各层盘里平均摆放，按承重上限够吗？",
                ]), "p721a87270e6582b0", "浅盘款", "load_limit", True, "", "da5f921263233b7b9",
                                 comparison="18公斤")
            with self.subTest(route=route, kind="redistributed"):
                self.assert_fact(self.play(route, [
                    "丘原分层车浅盘款，原想把18公斤零件挂在把手，现把同一批零件全部平铺到各层托盘，按承重上限够吗？",
                ]), "p721a87270e6582b0", "浅盘款", "load_limit", True, "", "da5f921263233b7b9",
                                 comparison="18公斤")
            with self.subTest(route=route, kind="mixed"):
                self.assert_non_answer(self.play(route, [
                    "丘原分层车浅盘款，零件大部分平铺在各层，另外有3公斤在把手上吊着，合计18公斤，按承重上限够吗？",
                ]))
            with self.subTest(route=route, kind="history_tied_hook"):
                self.assert_non_answer(self.play(route, [
                    "丘原分层车浅盘款，托盘里平均摆放的零件一共18公斤，按承重上限够吗？",
                    "换了另一批货物，仍按原来的规格看，沿把手挂起来，盘里空着。",
                    "新一批总共19公斤，按原来的上限核一下。",
                ]))

    def test_record_width_versus_record_sleeve_exterior(self):
        for route in (dialogue.CHAT, dialogue.KNOWLEDGE):
            with self.subTest(route=route, kind="interior"):
                self.assert_fact(self.play(route, [
                    "云轨唱片套侧开版，我先把唱片抽出来，重新沿套口横放，插进去那边宽0.321米，适配宽度够吗？",
                ]), "p4803b45523f08ab5", "侧开版", "fit_limit", True, "", "da2dd9e6e1ed91b97",
                                 comparison="0.321米")
            with self.subTest(route=route, kind="updated_interior"):
                self.assert_fact(self.play(route, [
                    "云轨唱片套侧开版，原先想把空套塞进柜格，后来改为把唱片插进套口，实际插进去那边宽0.321米，适配宽度够吗？",
                ]), "p4803b45523f08ab5", "侧开版", "fit_limit", True, "", "da2dd9e6e1ed91b97",
                                 comparison="0.321米")
            with self.subTest(route=route, kind="exterior"):
                self.assert_non_answer(self.play(route, [
                    "云轨唱片套侧开版，我先把唱片抽出来，然后想把整个空套塞到只有0.321米宽的墙槽，按外宽可以吗？",
                ]))

    def test_return_to_the_recorded_variant_after_leaving_another_topic(self):
        for route in (dialogue.CHAT, dialogue.KNOWLEDGE):
            with self.subTest(route=route):
                reply = self.play(route, [
                    "弦月学习钟静音版的单次计时上限是多少？",
                    "延保或保修期限要怎么看？",
                    "延保那是替朋友问的，我这会儿先不聊那个。前头看中的静音版，顺一下它的本体用料就行。",
                ])
                self.assert_fact(reply, "p26bff83a0731b1b0", "静音版", "material", "ABS塑料", "", "dd39a8d4444dddd5e")

    def test_order_paid_amount_in_two_natural_registers(self):
        endpoint = BASE + "/chat"
        for question in (
            "麻烦查 CO-1002 那笔，我当时下单总共从银行卡扣走几块钱？",
            "请问 CO-1002 这张订单实际付的人民币总额是多少？",
        ):
            with self.subTest(question=question):
                body = {"question": question}
                guest = self.fixture.request(self.base, endpoint, body)
                owner = self.fixture.request(self.base, endpoint, body, token=self.fixture.b)
                other = self.fixture.request(self.base, endpoint, body, token=self.fixture.a)
                self.assertEqual((guest[0], owner[0], other[0]), (401, 200, 404), (guest, owner, other))
                self.assertEqual(owner[1].get("facts", {}).get("paid_cents"), 10100, owner)


if __name__ == "__main__":
    unittest.main(verbosity=2)
