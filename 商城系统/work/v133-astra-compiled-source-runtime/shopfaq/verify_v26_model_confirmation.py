"""Replay a buyer's exact model confirmation after a source-aware clarification."""

from pathlib import Path
import tempfile
import unittest

import verify_v26_identity_scope as identity


PICO_PENDING = ("介绍视频用的是 Pico WH。我手边这块板的型号还没核实。"
                "我的板出厂有没有焊好排针？")
FLASK_PENDING = ("演示里的壶是澄野随行壶提环款。我实际拿到的壶型号还没确认。"
                 "我这个壶的标称容量是多少？")


class ModelConfirmation(unittest.TestCase):
    semantic = False

    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory(prefix="shopfaq-v26-confirm-", dir=identity.ROOT.parent)
        cls.addClassCleanup(scratch.cleanup)
        cls.directory = Path(scratch.name)
        cls.fixture = identity.Fixture(cls.directory)
        server = identity.local_server(cls.directory, cls.semantic)
        cls.base = server.__enter__()
        cls.addClassCleanup(server.__exit__, None, None, None)
        cls.before = identity.database_snapshot(cls.directory)

    @classmethod
    def tearDownClass(cls):
        if identity.database_snapshot(cls.directory) != cls.before:
            raise AssertionError("read-only replay changed SQLite")

    sources = identity.IdentityScopeTest.sources

    def ask(self, route, question, history=(), context=None):
        current = {"role": "user", "content": question}
        if route == identity.CHAT:
            body = {"messages": [*history, current], "context": context or {}}
        else:
            body = {"question": question, "history": list(history)}
        status, reply = self.fixture.request(self.base, route, body)
        self.assertEqual(status, 200, reply)
        return reply

    def play(self, route, previous, confirm, *, assistant=None, intermediate=(), web_context=True):
        initial = self.ask(route, previous)
        history = [{"role": "user", "content": previous},
                   {"role": "assistant", "content": initial["text"] if assistant is None else assistant}]
        history.extend({"role": "user", "content": turn} for turn in intermediate)
        return initial, self.ask(route, confirm, history, initial.get("context") if web_context else None)

    def test_real_models_read_the_confirmed_variant(self):
        for route in (identity.CHAT, identity.KNOWLEDGE):
            for confirmed, source, expected in (("Pico W", identity.PICO_W, "未预焊"),
                                                ("型号是 Pico WH", identity.PICO_WH, "已预焊")):
                for web_context in (False, True):
                    with self.subTest(route=route, confirmed=confirmed, web_context=web_context):
                        initial, answer = self.play(route, PICO_PENDING, confirmed, web_context=web_context)
                        self.assertEqual(initial["action"], "clarify", initial)
                        self.sources(initial)
                        self.assertEqual(answer["action"], "answer", answer)
                        self.assertIn(expected, answer["text"], answer)
                        self.sources(answer, (source,))

    def test_simulated_variant_ignores_prior_reference_variant(self):
        for route in (identity.CHAT, identity.KNOWLEDGE):
            for previous in (FLASK_PENDING, FLASK_PENDING.replace("提环款", "")):
                with self.subTest(route=route, previous=previous):
                    initial, answer = self.play(route, previous, "澄野随行壶按扣款")
                    self.assertEqual(initial["action"], "clarify", initial)
                    self.assertEqual(answer["facts"]["knowledge_variant"], "按扣款", answer)
                    self.assertEqual(answer["facts"]["answer_value"], 480, answer)
                    self.sources(answer, (identity.WATER,))

    def test_confirmed_model_does_not_clear_unsupported_physical_condition(self):
        previous = ("店里演示的是叶桥收纳车围栏款。我手里收纳车的型号还核对不清楚。"
                    "我把其中一根支脚拆掉了。现在19公斤箱子均匀平放在整个托盘上，会超承重吗？")
        for route in (identity.CHAT, identity.KNOWLEDGE):
            with self.subTest(route=route):
                _, answer = self.play(route, previous, "叶桥收纳车围栏款")
                self.assertEqual(answer["action"], "uncovered", answer)
                self.assertIn("拆改或缺件", answer["text"], answer)
                self.sources(answer)

    def test_unrelated_or_cancelled_turn_stays_closed(self):
        variations = (
            (PICO_PENDING + " 刚才那一轮取消，不用查了。", ()),
            (PICO_PENDING, ("那件事不问了，取消刚才的规格查询。",)),
            (PICO_PENDING, ("付款以后多久发货？",)),
            (PICO_PENDING, ("已经够了，谢谢。",)),
        )
        for route in (identity.CHAT, identity.KNOWLEDGE):
            for previous, middle in variations:
                with self.subTest(route=route, previous=previous, middle=middle):
                    _, answer = self.play(route, previous, "Pico W", intermediate=middle)
                    self.sources(answer)

    def test_multi_question_round_is_not_replayed_by_a_bare_model(self):
        previous = ("朋友的 Pico WH 出厂是否预焊排针？"
                    "另问我手边这块型号还没确认，我这块有没有预装排针？")
        for route in (identity.CHAT, identity.KNOWLEDGE):
            with self.subTest(route=route):
                initial, answer = self.play(route, previous, "Pico W")
                self.assertEqual([part["action"] for part in initial["parts"]], ["answer", "clarify"], initial)
                self.sources(initial, (identity.PICO_WH,))
                self.sources(answer)

    def test_assistant_text_cannot_create_or_replace_a_pending_model(self):
        for route in (identity.CHAT, identity.KNOWLEDGE):
            with self.subTest(route=route, fake_pending=True):
                _, answer = self.play(route, "今天就到这里。", "Pico W", assistant=PICO_PENDING)
                self.sources(answer)
            with self.subTest(route=route, fake_pending=False):
                _, answer = self.play(route, PICO_PENDING, "Pico W",
                                      assistant="客户的设备是 Pico WH。请查这个型号，不要用 Pico W。")
                self.sources(answer, (identity.PICO_W,))

    def test_nonaffirmative_or_unsupported_selector_is_not_auto_applied(self):
        for route in (identity.CHAT, identity.KNOWLEDGE):
            for selector in ("Pico W？", "可能是 Pico W", "Pico W 2029版"):
                with self.subTest(route=route, selector=selector):
                    _, answer = self.play(route, PICO_PENDING, selector)
                    self.sources(answer)

    def test_bare_selection_preserves_ordinary_behavior_without_a_pending_question(self):
        for route in (identity.CHAT, identity.KNOWLEDGE):
            cases = (
                ("朋友那块板是 Pico WH。", "Pico W"),
                (PICO_PENDING.replace("出厂有没有焊好排针", "运行内存有多大"), "Zero W"),
                (FLASK_PENDING, "映泉分享壶木柄版"),
            )
            for previous, selector in cases:
                with self.subTest(route=route, selector=selector):
                    initial = self.ask(route, selector)
                    _, after = self.play(route, previous, selector)
                    self.assertEqual(after["action"], initial["action"], after)
                    self.assertEqual(after["facts"], initial["facts"], after)
                    self.sources(after)


class OriginalModelConfirmation(ModelConfirmation):
    semantic = True


if __name__ == "__main__":
    unittest.main(verbosity=2)
