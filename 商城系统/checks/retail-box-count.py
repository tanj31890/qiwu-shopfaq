"""Check printed box counts against SKU options and the normal read-only storefront consultation."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import sys
from urllib.request import Request,urlopen

WORK = Path(__file__).resolve().parents[1] / "work"
sys.path.insert(0,str(WORK/"v169-recovery"))
from retail_box_count import consult


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    args=parser.parse_args()
    def ask(sku,question,quantity=1):
        request=Request(args.origin.rstrip("/")+"/api/store/consult",json.dumps(dict(
            sku=sku,question=question,quantity=quantity,catalogue_context=None)).encode(),
            {"Content-Type":"application/json"})
        with urlopen(request,timeout=40) as response:
            return json.load(response)
    catalogue=json.loads((WORK/"v169-runtime/retail-products.json").read_bytes())
    options=[(v["id"],int(match[1])) for row in catalogue for v in row["variants"]
             if (match:=re.fullmatch(r"(\d+) boxes",v["attributes"].get("包装规格",""),re.I))]
    assert len(options)>=22
    def published(option):
        sku,count=option
        result=ask(sku,"订一份饼干总共发几盒？",2)
        assert result.get("qualification")==f"所选包装每份含 {count} 盒。",(sku,result)
        assert result["recommendation"]=={"basis":"matched","fields":["包装规格"]}
        assert "buying" not in result
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(published,options))
    sku="RETAIL-partake-43267709108322"
    assert "合计 12 盒" in ask(sku,"买两份总共几盒？",1)["qualification"]
    assert "合计 18 盒" in ask(sku,"按当前数量一共收到几盒？",3)["qualification"]
    assert "合计" not in ask(sku,"每份几盒？",3)["qualification"]
    assert "未注明单盒净重" in ask(sku,"一盒重多少克？")["message"]
    assert "stock" in ask(sku,"现在库存还有几盒？")["buying"]
    row={"store":{"attributes":{"包装规格":"6 Boxes"}},"fields":{"包装规格":{}}}
    for question in ("每个口味分别几盒？","每盒里面几包？","快递会分成几盒？","另一款会发几盒？",
                     "赠品送几盒？","12盒装一份有几盒？","订两箱总共几盒？","订一份要多少钱？"):
        assert consult([row],question,1) is None,question
    for unsupported in ("6 x 12 oz","12 ct","6 boxes / 12 boxes","6 Boxes + 1 Bag",""):
        other={**row,"store":{"attributes":{"包装规格":unsupported}}}
        assert consult([other],"一份有几盒？",1) is None
    assert consult([row],"订两份还是三份，总共多少盒？",1)["mode"]=="clarify"
    assert consult([row,row],"一份有几盒？",1) is None
    print(f"{len(options)} real box-count SKU consultations passed; explicit/current quantities, weight, stock,"
          " mixed layers, other options and ambiguous pack boundaries verified.")


if __name__=="__main__":
    main()
