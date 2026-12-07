"""Reproduce missing legacy metadata on published product pages over ordinary HTTP."""
import json
from http.client import RemoteDisconnected
from pathlib import Path
import sys
from urllib.request import Request, urlopen

from verify import HERE, replay, v142


def run(out):
    out.mkdir(exist_ok=False, parents=True)
    cases = [
        ("v58-ergotron-45-241-026", "Ergotron LX 桌装显示器支架 45-241-026", "如果改用特别的内管，固定外壳的厚度是多少？"),
        ("v58-steelcase-435a00", "Steelcase Series 1 办公椅 435A00", "如果更换调节杆，外套的材质有记录吗？"),
    ]
    results = []
    for version in ("v142-state-http", "v143-state-http"):
        root = out / version
        root.mkdir()
        v142.HERE = HERE.parent / version
        with v142.service(root, "verified", None, 5) as url:
            for sku, name, query in cases:
                request = Request(url + "/api/public-page-selection", data=json.dumps(dict(public_sku=sku)).encode(),
                                  headers={"Content-Type":"application/json", "Origin":url})
                with urlopen(request) as opened:
                    page = json.load(opened)["page_selection"]
                for route in replay.live.ROUTES:
                    for entry in ("history", "page"):
                        payload = replay.body(route, [name, query] if entry == "history" else [query])
                        if entry == "page":
                            payload["page_selection"] = page
                        try:
                            status, response = replay.live.call(url, route, payload)
                            refs = list(replay.readbacks(url, response))
                        except RemoteDisconnected:
                            status, refs = "RemoteDisconnected", []
                        results.append(dict(version=version, entry=entry, route=route, sku=sku, status=status, refs=refs))
    (out / "summary.json").write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print([(version, sum(r["status"]==200 for r in results if r["version"]==version)) for version in ("v142-state-http", "v143-state-http")])
    assert all(r["status"]==200 and not r["refs"] for r in results if r["version"]=="v143-state-http")


if __name__ == "__main__":run(Path(sys.argv[1]).resolve())
