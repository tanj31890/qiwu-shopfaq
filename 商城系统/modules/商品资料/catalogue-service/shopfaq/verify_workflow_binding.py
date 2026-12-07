"""Exercise live requests, independent parts, and public transaction gating."""

from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode

from verify_backend import BASE, Fixture


ROOT = Path(__file__).resolve().parent
DIAMETER = "PUBLIC/epa-2318570-fan_diameter"
LOCATION = "PUBLIC/epa-2318570-use_location"
HIGH_POWER = "PUBLIC/epa-2323480-high_speed_power"
CASES = (
    ("62SGZ-L，低速档功耗写在外箱上，我只问吊扇直径是多少？", (DIAMETER,)),
    ("62SGZ-L，吊扇直径是多少？改口，只要适用环境。", (LOCATION,)),
    ("62SGZ-L的扇叶换过。它现在的吊扇直径是多少？", (None,)),
    ("62SGZ-L，查吊扇直径，外箱磨花了，另外我订单实付多少？", (DIAMETER, None)),
    ("分别查62SGZ-L的吊扇直径和300168NI的高速档功耗。", (DIAMETER, HIGH_POWER)),
    ("分别查62SGZ-L的吊扇直径和300168NI的低速档功耗。", (DIAMETER, None)),
)


def main():
    for model in (None, ROOT / "v5_models" / "field-router.json"):
        with TemporaryDirectory(prefix="public-binding-") as directory:
            app = Fixture(Path(directory))
            with app.running(operator=False, semantic_model=model) as host:
                for route in ("/api/chat", BASE + "/knowledge"):
                    for question, expected in CASES:
                        payload = {"question": question} if route.endswith("/knowledge") else {
                            "messages": [{"role": "user", "content": question}]
                        }
                        status, reply = app.request(host, route, payload, token=app.a)
                        assert status == 200, (route, status, reply)
                        parts = reply.get("parts", [reply])
                        refs = [tuple(item["id"] for item in part["citations"]) for part in parts]
                        assert refs == [(wanted,) if wanted else () for wanted in expected], (route, question, refs)
                        for part, wanted in zip(parts, expected, strict=True):
                            if wanted:
                                ref, = part["citations"]
                                suffix = urlencode({"id": ref["id"], "version": ref["version"]})
                                code, evidence = app.request(host, "/api/evidence?" + suffix)
                                assert code == 200 and all(evidence[key] == value for key, value in ref.items()), ref
                            else:
                                assert part["action"] in {"clarify", "uncovered"}, part
                            assert not any(key == "order_id" or key.endswith("_cents") for key in part["facts"]), part
    print("24 public workflow checks passed.")


if __name__ == "__main__":
    main()
