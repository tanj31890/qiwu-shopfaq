"""Real HTTP comparisons with explicit operand and evidence scope."""

import unittest

import verify_v10_dialogue as dialogue


ROUTES = (dialogue.CHAT, dialogue.KNOWLEDGE)
BOTTLE = ("paf8f19532ac6e577", "压泵款", "fill_limit", "d58592132b0a1669e")
SLOT = ("p7e8200df80a9ed28", "立放款", "fit_limit", "dc5c63d6dc09a2ef6")
CART = ("p7c7187c71a6b2e4c", "围栏款", "load_limit", "d8a2f58c5bc9f9d6d")
TIMER = ("p6a3a74fae070a2ae", "旋钮款", "time_limit", "dd46189dc7ef54833")
SLEEVE = ("p4803b45523f08ab5", "侧开版", "fit_limit", "da2dd9e6e1ed91b97")
JAR = ("pfae0464bb4e8a8cb", "滑盖款", "fill_limit", "d2665487078429f3a")
CLIP = ("p1ec3c8a2094f9416", "翻页款", "fit_limit", "d8d1bae645d52842f")


class PhysicalScope(dialogue.DialogueAcceptance):
    def compares(self, route, questions, spec, amount, within):
        product, variant, field, document = spec
        self.assert_fact(self.play(route, questions), product, variant, field, within, "", document, comparison=amount)

    def test_external_destination_and_product_receiver(self):
        for route in ROUTES:
            for question in (
                "岸禾文件槽立放款，铁皮柜空位净宽24.5厘米，打算把整个文件槽推进这个空位，能放得下吗？",
                "我想把岸禾文件槽立放款整体滑进桌下的卡位，卡位净宽24.5厘米，放得下吗？",
            ):
                with self.subTest(route=route, question=question):
                    self.assert_non_answer(self.play(route, [question]))
            with self.subTest(route=route, role="receiver"):
                self.compares(route, [
                    "岸禾文件槽立放款，铁皮柜里的册子我拿出来了，宽24.5厘米，把文件册推进这只槽里，能放得下吗？",
                ], SLOT, "24.5厘米", True)

    def test_local_anchor_is_distinct_from_load_on_deck(self):
        for route in ROUTES:
            for layout, within in (
                ("把23公斤的工具箱用扎带勒在侧围栏上，箱体不碰底板", None),
                ("23公斤工具箱只由固定扣提住，整个底盘不接触货物", None),
                ("把23公斤的货平放在完整底板上，扎带只防止滑动，不承担重量", True),
            ):
                with self.subTest(route=route, layout=layout):
                    questions = [f"叶桥收纳车围栏款，{layout}，会超过整车标称承重吗？"]
                    if within is None:
                        self.assert_non_answer(self.play(route, questions))
                    else:
                        self.compares(route, questions, CART, "23公斤", within)

    def test_reported_amount_does_not_become_actual_after_comma(self):
        for route in ROUTES:
            for preface in ("页面上说是这样，液体只倒过70毫升", "分装说明里的原话是这样，先倒过70毫升"):
                for actual in ("本次液体还没有实际量过", "我自己刚量了这次要灌的液体是83毫升"):
                    with self.subTest(route=route, preface=preface, actual=actual):
                        questions = [f"泊站分装瓶压泵款，{preface}。{actual}，一次能装完吗？"]
                        if "83毫升" in actual:
                            self.compares(route, questions, BOTTLE, "83毫升", False)
                        else:
                            self.assert_non_answer(self.play(route, questions))

    def test_same_operation_total_and_excluded_component(self):
        for route in ROUTES:
            for plan, amount, within in (
                ("一小壶180毫升，另有90毫升，准备一起倒进这一罐，一趟能倒完吗", "180毫升 + 90毫升", False),
                ("一小壶180毫升，另有90毫升是旁边杯里的，不参与这次灌装，前面小壶一趟能倒完吗", "180毫升", True),
            ):
                with self.subTest(route=route, amount=amount):
                    self.compares(route, [f"青穗佐料罐滑盖款，{plan}？"], JAR, amount, within)

    def test_operational_question_is_not_replaced_with_nominal_limit(self):
        for route in ROUTES:
            with self.subTest(route=route, power="continuous"):
                self.compares(route, ["米丘厨房钟旋钮款，我想一口气定55分钟，设一次能倒数完吗？"],
                              TIMER, "55分钟", True)
            with self.subTest(route=route, power="interrupted"):
                self.assert_non_answer(self.play(route, [
                    "米丘厨房钟旋钮款，我想一口气定55分钟，卸下来重装电池后能接着倒数吗？",
                ]))

    def test_explicit_axis_applies_to_sleeve_opening(self):
        for route in ROUTES:
            for edge, amount, within in (("短边", "30.5厘米", True), ("长边", "35厘米", False)):
                with self.subTest(route=route, edge=edge):
                    self.compares(route, [
                        f"云轨唱片套侧开版，同一块保护片短边30.5厘米、长边35厘米，最后用{edge}横着对齐套口，适配宽度够吗？",
                    ], SLEEVE, amount, within)

    def test_named_payload_is_selected_without_requiring_the_other_dimension(self):
        for route in ROUTES:
            for label, amount, within in (("石青", "30厘米", True), ("雁棕", "32厘米", False)):
                with self.subTest(route=route, label=label):
                    self.compares(route, [
                        f"苇线画纸夹翻页款，石青纸宽30厘米，雁棕纸宽32厘米。今天用{label}那张往夹口放，适配宽度够吗？",
                    ], CLIP, amount, within)

    def test_explicit_units_are_converted_without_rounding(self):
        for route in ROUTES:
            for reading, within in (("12.2英寸", True), ("12.21英寸", False)):
                with self.subTest(route=route, reading=reading):
                    self.compares(route, [
                        f"苇线画纸夹翻页款，现在想把宽{reading}的纸装入夹口，适配宽度够吗？",
                    ], CLIP, reading, within)
            for reading, within in (("52.9磅", True), ("53磅", False)):
                with self.subTest(route=route, reading=reading):
                    self.compares(route, [
                        f"叶桥收纳车围栏款，在完整底板上均匀放好{reading}的货，会超过整车标称承重吗？",
                    ], CART, reading, within)


if __name__ == "__main__":
    unittest.main(verbosity=2)
