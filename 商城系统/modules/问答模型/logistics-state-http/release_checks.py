"""Check restored registry failure isolation and anonymous fulfillment through both HTTP routes."""
import json
from pathlib import Path
from shutil import copyfile
import sys
from tempfile import TemporaryDirectory

from verify import HERE, replay, service


def registry_cases():
    sys.path.insert(0, str(replay.SITE))
    import catalogue_basis
    import registry_basis

    good = registry_basis.install()
    assert all(good.values())
    result = {"valid": good}
    with TemporaryDirectory() as tmp:
        empty = Path(tmp)
        result["absent"] = registry_basis.install(empty)
        assert not any(result["absent"].values())
        assert not catalogue_basis._manufacturer_rows() and not catalogue_basis._columns()
        for name in good:
            copyfile(registry_basis.REGISTRY / name, empty / name)
        (empty / "registry-manufacturer.json").write_bytes(b'{"schema_version":1,"rows":[]}')
        result["changed"] = registry_basis.install(empty)
        assert result["changed"] == dict(good, **{"registry-manufacturer.json": 0})
        assert len(catalogue_basis._columns()) == good["registry-columns.json"]
    assert registry_basis.install() == good
    return result


def test_anonymous(out):
    cases = [
        ("no_model", ["我这笔订单实际寄出的是什么颜色？"], True),
        ("read_record", ["请查我的订单，包裹装箱清单实际登记的型号是什么？"], True),
        ("different_brand", ["我买的是 Makita XPH14Z。", "我这一单寄给我的机身是什么版本？"], True),
        ("own_measurement", ["我在现场实测的机器重量是多少？"], False),
        ("foreign_order", ["我朋友的订单实际寄出的是什么颜色？"], False),
        ("policy", ["下单前，包裹一般寄出的是什么颜色？"], False),
        ("hypothesis", ["如果是我的订单，卖家实际寄出的是什么颜色？"], False),
        ("change", ["请取消我的订单，然后重新发货。"], False),
    ]
    result = []
    with service(out, "verified", None, 5) as url:
        for route in replay.live.ROUTES:
            for key, turns, must_authorize in cases:
                status, response = replay.live.call(url, route, replay.body(route, turns))
                parts = response.get("parts") or [response]
                canonical = any(set(p.get("missing", [])) == {"authorization", "order_id", "order_line"} for p in parts)
                assert status == 200 and canonical == must_authorize, (route, key, parts)
                assert not replay.readbacks(url, response), (route, key)
                if must_authorize:
                    assert len(parts) == 1 and parts[0]["action"] == "clarify" and "本人" in parts[0]["text"]
                result.append(dict(route=route, case=key, status=status, required_scoped_order=canonical))
    return result


if __name__ == "__main__":
    out = Path(sys.argv[1]).resolve()
    out.mkdir(parents=True, exist_ok=False)
    result = dict(registry=registry_cases(), anonymous=test_anonymous(out))
    (out / "summary.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(result["registry"], len(result["anonymous"]))
