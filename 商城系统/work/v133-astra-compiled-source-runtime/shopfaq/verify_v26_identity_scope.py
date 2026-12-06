"""Exercise source roles and model confirmation through the local HTTP service."""

from contextlib import contextmanager
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.parse import urlencode
import unittest

from verify_backend import BASE, Fixture


ROOT = Path(__file__).resolve().parent
CATALOGUE = ROOT / "v24_sources" / "raspberry-pi.jsonl"
ORIGINAL = ROOT / "v5_models" / "field-router.json"
CHAT, KNOWLEDGE, PUBLIC = "/api/chat", BASE + "/knowledge", BASE + "/public-specs"
PICO_W = "PUBLIC/v24-rpi-pico-w-gpio_headers_installed"
PICO_WH = "PUBLIC/v24-rpi-pico-wh-gpio_headers_installed"
TOPEAK = "PUBLIC/v7-topeak-trda-1-pump_pressure"
WATER = "p09c88f3887fa2fb4/d8d5ffa81ff11da41"


@contextmanager
def local_server(directory, semantic):
    spec = ["--semantic-model", str(ORIGINAL)] if semantic else []
    command = [sys.executable, "-X", "utf8", "-u", "-B", str(ROOT / "server.py"), "--port", "0",
               "--commerce-api", "--support-db", str(directory / "tickets.sqlite3"),
               "--commerce-db", str(directory / "commerce.sqlite3"),
               "--commerce-access-db", str(directory / "sessions.sqlite3"),
               "--results", str(directory / "empty"), "--spec-catalog", str(CATALOGUE), *spec]
    environment = {key: value for key, value in os.environ.items() if key != "SHOPFAQ_OPERATOR_KEY"}
    process = subprocess.Popen(command, cwd=ROOT, env=environment, stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, encoding="utf-8")
    try:
        message = process.stdout.readline().strip()
        if not message.startswith("Local portal http://127.0.0.1:"):
            raise RuntimeError("isolated service unavailable")
        yield message.split()[-1]
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=10)
        process.stdout.close()


def database_snapshot(directory):
    return {path.name: sha256(path.read_bytes()).hexdigest() for path in directory.glob("*.sqlite3*")}


class IdentityScopeTest(unittest.TestCase):
    semantic = False

    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory(prefix="shopfaq-v26-identity-", dir=ROOT.parent)
        cls.addClassCleanup(scratch.cleanup)
        cls.directory = Path(scratch.name)
        cls.fixture = Fixture(cls.directory)
        server = local_server(cls.directory, cls.semantic)
        cls.base = server.__enter__()
        cls.addClassCleanup(server.__exit__, None, None, None)
        cls.before = database_snapshot(cls.directory)

    @classmethod
    def tearDownClass(cls):
        if database_snapshot(cls.directory) != cls.before:
            raise AssertionError("read-only replay changed SQLite")

    def ask(self, route, question, history=(), product_id=None):
        current = {"role": "user", "content": question}
        if route == CHAT:
            payload = {"messages": [*history, current]}
            if product_id:
                payload["context"] = {"public_product_id": product_id}
        else:
            payload = {"question": question}
            if route == KNOWLEDGE and history:
                payload["history"] = list(history)
            if product_id:
                payload["product_id"] = product_id
        status, body = self.fixture.request(self.base, route, payload)
        self.assertEqual(status, 200, body)
        return body

    def sources(self, reply, expected=()):
        self.assertEqual([source["id"] for source in reply["citations"]], list(expected), reply)
        for source in reply["citations"]:
            route = "/api/evidence?" + urlencode({"id": source["id"], "version": source["version"]})
            code, body = self.fixture.request(self.base, route)
            self.assertEqual(code, 200, body)
            self.assertEqual(source, {key: body.get(key) for key in source})

    def no_model(self, reply):
        self.assertEqual(reply["action"], "clarify", reply)
        self.assertIn("product_id", reply["missing"], reply)
        self.sources(reply)

    def test_reference_board_and_customer_board_are_different_targets(self):
        questions = (
            "视频里举例用的是 Pico WH，我手边这块板的型号还没确认。我的板出厂有没有焊好排针？",
            "朋友那块是 Pico WH。我的板贴纸磨花了，型号暂时查不到，我想核对我这块的预装排针状态。",
            "我这块板的铭牌字迹看不清。参考表写 Pico WH；我自己的排针是不是预装的？",
            "朋友的板是 Pico WH。我自己的有预装排针吗？",
            "我自己的板可能是 Pico WH，我这块出厂有没有焊好排针？",
        )
        for route in (CHAT, KNOWLEDGE, PUBLIC):
            for question in questions:
                with self.subTest(route=route, question=question):
                    self.no_model(self.ask(route, question))

    def test_confirmed_listing_and_intentional_third_party_are_covered(self):
        cases = (
            ("我的旧板型号看不清。现在确认新板是 Pico WH，这块预装排针吗？", PICO_WH),
            ("我现在确定买 Pico W，朋友的型号还不清楚。Pico W 的排针是预焊的吗？", PICO_W),
            ("我这块板是什么型号还不清楚。朋友用的是 Pico WH，我只问朋友那块有无预装排针？", PICO_WH),
            ("我自己的型号没有确认。这里只查资料里的 Pico WH，排针预装了吗？", PICO_WH),
            ("我旧气筒牌子磨掉了，打算买 TRDA-1，查这款气筒标称最高压力是多少？", TOPEAK),
            ("我刚才只说可能是 Pico WH。现在我的板是 Pico W，这块有没有预装排针？", PICO_W),
        )
        for route in (CHAT, KNOWLEDGE, PUBLIC):
            for question, source in cases:
                with self.subTest(route=route, question=question):
                    self.sources(self.ask(route, question), (source,))

    def test_comparison_is_a_named_pair_not_a_claim_about_the_customer(self):
        question = "我的板型号没确认。只对比 Pico WH 和 Pico W 的预装排针，二者分别怎么样？"
        for route in (CHAT, KNOWLEDGE, PUBLIC):
            with self.subTest(route=route):
                self.sources(self.ask(route, question), (PICO_WH, PICO_W))

    def test_prior_selector_does_not_override_current_explicit_uncertainty(self):
        question = "我换了另一块板，这块型号看不清，自己的板预装排针吗？"
        for route in (CHAT, KNOWLEDGE, PUBLIC):
            with self.subTest(route=route):
                self.no_model(self.ask(route, question, product_id="v24-rpi-pico-wh"))

    def test_separate_named_lookup_and_current_own_unknown(self):
        question = ("朋友的 Pico WH 出厂是否预焊排针？"
                    "另问我手边这块型号还没确认，我这块有没有预装排针？")
        for route in (CHAT, KNOWLEDGE, PUBLIC):
            with self.subTest(route=route):
                response = self.ask(route, question)
                self.assertEqual([part["action"] for part in response["parts"]], ["answer", "clarify"], response)
                self.sources(response, (PICO_WH,))

    def test_actual_variant_after_example_in_store_catalogue(self):
        bad = "演示里用的是澄野随行壶按扣款。我手上的壶型号还没确认。我的壶标称容量是多少？"
        good = "演示里用另一只壶。我已确认自己的新壶是澄野随行壶按扣款。标称容量是多少？"
        for route in (CHAT, KNOWLEDGE):
            with self.subTest(route=route, confirmed=False):
                self.no_model(self.ask(route, bad))
            with self.subTest(route=route, confirmed=True):
                response = self.ask(route, good)
                self.assertEqual(response["facts"]["answer_value"], 480, response)
                self.assertEqual(len(response["citations"]), 1, response)
                self.sources(response, (WATER,))

    def test_explicit_confirmation_after_prior_source_role(self):
        prior = {"role": "user", "content": "店家用 Pico WH 做示例。我的板型号还没确认，出厂有没有预装排针？"}
        question = "我刚核实了，手上的板是 Pico W。这块板的排针预装了吗？"
        for route in (CHAT, KNOWLEDGE):
            with self.subTest(route=route):
                self.sources(self.ask(route, question, (prior,)), (PICO_W,))


class OriginalModelIdentityTest(IdentityScopeTest):
    semantic = True


if __name__ == "__main__":
    unittest.main(verbosity=2)
