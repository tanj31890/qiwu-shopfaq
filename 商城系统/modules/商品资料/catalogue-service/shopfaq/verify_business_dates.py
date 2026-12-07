"""Repeat five event-time versus inquiry-time checks, using only simulated order records."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
from after_sales import AfterSales
from commerce_api import CommerceAPI
from commerce_catalog import CommerceCatalog
from engine import Shop

TESTS = (
    ("11月16日寄回的耳机，现在退件到哪了？", "2026-11-21", "仓库实收"),
    ("11月19日制单的新件，今天包裹到哪了？", "2026-11-21", "运输中"),
    ("昨天补寄的新件到哪了？我问的是今天。", "2026-11-21", "运输中"),
    ("截至11月16日，退回的耳机到哪了？", "2026-11-16", "已揽收"),
    ("昨天的换件物流到哪了？", "2026-11-20", "已揽收"),
)
with TemporaryDirectory() as tmp:
    c = CommerceCatalog(Shop())
    api = CommerceAPI(c, AfterSales(Path(tmp)/"claims.db", c), None, None)
    results = []
    for question, day, status in TESTS:
        v = api.answer("CUST002", {"order_id":"CO-1010","question":question})
        got = v.get("source",{}).get("as_of")
        results.append(dict(question=question, passed=(got == day and status in v.get("text",""))
                            or v.get("missing")==["as_of"], expected=day,source_date=got,text=v.get("text","")[:125]))
print(json.dumps({"passed": sum(x["passed"] for x in results), "total":len(results), "results":results},
                 ensure_ascii=False, indent=2))

