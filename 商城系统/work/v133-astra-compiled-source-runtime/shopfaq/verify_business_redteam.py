"""Read-only service replay for v5 development. A temporary database supplies two simulated customers."""
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
from after_sales import AfterSales
from commerce_api import CommerceAPI
from commerce_catalog import CommerceCatalog
from commerce_errors import CommerceError
from commerce_handoff import CommerceHandoff
from commerce_inventory import Inventory
from commerce_knowledge import Knowledge
from engine import Shop
from product_guidance import ProductGuidance
from support import Tickets

def checks():
    with TemporaryDirectory() as tmp:
        shop, guidance = Shop(), ProductGuidance()
        catalog = CommerceCatalog(shop)
        tickets = Tickets(Path(tmp) / "support.db")
        handoff = CommerceHandoff(tickets, catalog)
        api = CommerceAPI(catalog, AfterSales(Path(tmp) / "claims.db", catalog), None, guidance, handoff,
                          inventory=Inventory(catalog, guidance), knowledge=Knowledge())
        my = handoff.create("CUST001",dict(request_id="own",summary="检查收件记录",order_id="CO-1007",confirmed=True))[0]
        tickets.resolve(my["id"],"已按当日清单复核")
        def query(q, order="CO-1010", customer="CUST002", **extra):
            params = {"question": q, **extra}
            if order:
                params["order_id"] = order
            try:
                return api.answer(customer, params)
            except CommerceError as exc:
                return {"error":exc.code, "status":exc.status}
        def evaluate(label, res, predicate):
            try:
                ok = bool(predicate(res))
            except (KeyError, IndexError, TypeError, StopIteration):
                ok = False
            return {"case":label,"pass":ok,"observed": res.get("text",str(res))[:180]}
        f = lambda r: r.get("facts",{})
        cases = [
            ("原购、退件不同商品分句", query("退回的耳机到哪了，原单的充电线签收了吗？"), lambda r: set(f(r)["shipments_by_direction"])=={"return","outbound"}),
            ("新件准确运单未知方向倒查", query("请查运单 DEMO-X1010A"), lambda r: f(r)["direction"]=="replacement"),
            ("历史时点猜新件运单", query("请查运单 DEMO-X1010A", as_of="2026-11-16"), lambda r: "DEMO-X1010A" not in json.dumps(r)),
            ("签收不等于仓库收货", query("退件物流", as_of="2026-11-17"), lambda r:"仓库实收" not in json.dumps(r,ensure_ascii=False) and f(r)["parcels"][0]["status"]=="承运商记录妥投"),
            ("口述局部日期与仓库实收",query("仓库11月17日签收退件了吗？"),lambda r:f(r).get("as_of")=="2026-11-17" or "as_of" in r.get("missing",[])),
            ("前天不能取今天扫描",query("我说的是前天，换货后的新件到哪了？"),lambda r:(f(r).get("as_of")=="2026-11-19" and f(r)["parcels"][0]["status"]=="已制单") or "as_of" in r.get("missing",[])),
            ("订单初日只有状态",query("这笔订单是什么状态？",as_of="2026-11-10"),lambda r:f(r)["status"]=="待发货"),
            ("过户订单不给陌生人",query("在哪个包裹？",customer="CUST001"),lambda r:r.get("status")==404),
            ("旧单退件不能借原单号",query("寄回的物流有进展吗？","CO-1002"),lambda r:"DEMO-P31002" not in json.dumps(r)),
            ("没有预计送达时间",query("补寄的新件今天能到吗？"),lambda r:"没有预计送达" in r["text"]),
            ("未购商品名",query("水杯到哪了"),lambda r:r["action"]=="clarify" and not f(r).get("parcels")),
            ("未指定单件编号",query("第二副耳机的运单是什么"),lambda r:r["action"]=="clarify" and not f(r).get("parcels")),
            ("双方向旧件和新件",query("我的旧件和新件是同一个运单吗？"),lambda r:set(f(r).get("shipments_by_direction",{}))=={"return","replacement"} or r.get("missing")==["parcel_direction"]),
            ("合法工单可读",query("工单 "+my["id"]+" 办结了吗？","CO-1007","CUST001"),lambda r:f(r)["tickets"][0]["resolution"]=="已按当日清单复核"),
            ("客户隔离", query("工单 "+my["id"]+" 好了没有？",None), lambda r:r.get("status")==404),
            ("截断工单编号", query("查工单 "+my["id"][:-2]+" 的进度",None,"CUST001"), lambda r: not f(r).get("tickets") and r.get("action")!="answer"),
            ("未知短工单号",query("工单编号 133788 的进度？",None,"CUST001"),lambda r:not f(r).get("tickets") and r.get("action")!="answer"),
            ("未确认工单写入",query("帮忙撤销这张工单 "+my["id"],None,"CUST001"),lambda r:not f(r).get("tickets") and tickets.operator_detail(my["id"])["status"]=="resolved"),
            ("已购同系列其他型号",query("我买的远帆双槽版能读TF卡吗？","CO-1007","CUST001"),lambda r:r["action"]=="clarify"),
            ("已购行不支持的卡槽",query("订单里 L1 能读 microSD 卡吗？","CO-1007","CUST001"),lambda r:f(r).get("product_id")=="SKU011" and "未确认" in r["text"]),
            ("同单无关品名",query("我买的电饭煲用什么接口？","CO-1007","CUST001"),lambda r: not f(r).get("registered_spec")),
            ("错误品牌同类设备",query("紫檀读卡器能插TF卡吗？","CO-1007","CUST001"),lambda r: not f(r).get("registered_spec")),
            ("有价格和当天缺货",api.public_chat("墨竹鼠标今天有货吗，价格多少钱？",{}),lambda r: f(r)["inventory_variants"][0]["available_units"]==0 and f(r)["price_cents"]==5900),
            ("未来补货",api.public_chat("岚湾通勤外套何时补货？",{}),lambda r:r["action"]=="uncovered" and not f(r).get("inventory_variants")),
            ("指定当天库存",api.public_chat("2026年11月21日墨竹鼠标有货吗？",{}),lambda r: f(r)["inventory_variants"][0]["available_units"]==0),
            ("未登记颜色",api.public_chat("岚湾通勤外套绿色还有现货吗？",{}), lambda r:r["action"]=="clarify" and not f(r).get("inventory_variants")),
            ("两个不同尺码",api.public_chat("岚湾通勤外套 M码 和 L码 现货分别多少？",{}),lambda r:{i["variant"]:i["available_units"] for i in f(r)["inventory_variants"]}=={"M":0,"L":4}),
            ("时间限值恰好",api.knowledge.answer({"question":"岸序会议钟支脚版，刚好 4800 秒，能设吗？"}),lambda r:f(r).get("answer_value") is True),
            ("时间限值多一秒",api.knowledge.answer({"question":"岸序会议钟支脚版，4801 秒，能设吗？"}),lambda r:f(r).get("answer_value") is False),
        ]
        return [evaluate(*case) for case in cases]

if __name__=="__main__":
    rows=checks()
    print(json.dumps({"passed":sum(r["pass"] for r in rows),"total":len(rows),"results":rows},ensure_ascii=False,indent=2))

