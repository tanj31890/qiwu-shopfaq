"""Replay the private commerce workflows over real loopback HTTP and SQLite."""

import argparse
import json
import os
import secrets
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from commerce_access import CustomerAccess
from verify_product import Checks, require


ROOT = Path(__file__).resolve().parent
BASE = "/api/commerce"
SALES = BASE + "/after-sales/claims"
QUOTE = BASE + "/after-sales/quote"
OPERATIONS = BASE + "/operator/claims"


class Fixture:
    def __init__(self, scratch):
        self.root = Path(scratch)
        self.access = CustomerAccess(self.root / "sessions.sqlite3", {"CUST001", "CUST002"})
        self.a = self.access.issue("CUST001")["token"]
        self.b = self.access.issue("CUST002")["token"]
        self.to_revoke = self.access.issue("CUST001")["token"]
        self.operator_key = secrets.token_hex(32)

    @contextmanager
    def running(self, enabled=True, operator=True, semantic_model=None):
        command = [sys.executable, "-X", "utf8", str(ROOT / "server.py"), "--port", "0",
                   "--support-db", str(self.root / "tickets.sqlite3")]
        if enabled:
            command += ["--commerce-api", "--commerce-db", str(self.root / "commerce.sqlite3"),
                        "--commerce-access-db", str(self.root / "sessions.sqlite3")]
            if semantic_model is not None:
                command += ["--semantic-model", str(semantic_model)]
        env = os.environ.copy()
        env.pop("SHOPFAQ_OPERATOR_KEY", None)
        if operator:
            command.append("--operator-ui")
            env["SHOPFAQ_OPERATOR_KEY"] = self.operator_key
        process = subprocess.Popen(command, cwd=ROOT, env=env, stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL, encoding="utf-8")
        try:
            line = process.stdout.readline().strip()
            require(line.startswith("Local portal http://127.0.0.1:"), "隔离进程未启动")
            yield line.split()[-1]
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=10)
            process.stdout.close()

    def request(self, base, path, body=None, token=None, operator=False, origin=None, visitor=None):
        data = None
        headers = {}
        if token:
            headers["Authorization"] = "Bearer " + token
        if operator:
            headers["X-ShopFAQ-Operator"] = self.operator_key
        if origin:
            headers["Origin"] = origin
        if visitor:
            headers["X-ShopFAQ-Visitor"] = visitor
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode()
            headers["Content-Type"] = "application/json"
        req = Request(base + path, data=data, headers=headers)
        try:
            with urlopen(req, timeout=10) as response:
                return response.status, json.load(response)
        except HTTPError as exc:
            return exc.code, json.load(exc)


def run(checks, fixture):
    committed = {}
    intake = {"order_id": "CO-1007", "line_id": "L1", "quantity": 1, "kind": "return",
              "opened": False, "reason": "模拟售后验收"}

    with fixture.running(enabled=False, operator=False) as url:
        def disabled():
            status, _ = fixture.request(url, BASE + "/orders", token=fixture.a)
            require(status == 404, "非启用状态开放了业务接口")
            require(not (fixture.root / "commerce.sqlite3").exists(), "默认启动创建了售后数据库")
            status, response = fixture.request(url, "/api/bootstrap")
            require(status == 200 and all("CO-" not in item["id"] for item in response["orders"]), "旧页面暴露独立业务单")

        checks.try_case("explicit_opt_in", disabled)

    with fixture.running() as url:
        def send(path, body=None, token=None, operator=False, origin=None):
            return fixture.request(url, path, body, token, operator, origin)

        def post_claim(kind=None, token=None):
            return send(SALES, {**(kind or intake), "request_id": secrets.token_hex(16)}, token=token or fixture.a)

        def step(claim, action, **fields):
            return send(f"{OPERATIONS}/{claim['id']}/transition",
                        {"action": action, "expected_revision": claim["revision"], "note": "模拟值班复核",
                         "request_id": secrets.token_hex(16), **fields}, operator=True)

        def order_ownership():
            require(send(BASE + "/orders")[0] == 401, "未验证会话可以访问订单")
            code, records = send(BASE + "/orders", token=fixture.a)
            require(code == 200 and {x["id"] for x in records["orders"]} == {"CO-1001", "CO-1007", "CO-1101", "CO-1103", "CO-1105"}, "订单列表归属错误")
            other = send(BASE + "/orders/CO-1002", token=fixture.a)
            missing = send(BASE + "/orders/CO-9999", token=fixture.a)
            require(other[0] == 404 and other == missing, "跨顾客状态可用于确认订单是否存在")
            code, response = send(BASE + "/orders/CO-1007", token=fixture.a)
            order = response["order"]
            require(code == 200 and order["paid"] is True and order["paid_cents"] == 9300, "订单实付记录不完整")
            require(order["lines"][0]["paid_unit_cents"] == 4650 and order["lines"][0]["quantity"] == 2, "行级实付记录失真")

        def historical_snapshot():
            code, response = send(BASE + "/orders/CO-1001?as_of=2026-09-16", token=fixture.a)
            order = response["order"]
            require(code == 200 and order["paid"] is False and order["paid_cents"] == 0, "待付款历史带入了未来支付")
            require(order["status"] == "待付款" and order["tracking"] is None and order["signed_on"] is None,
                    "历史订单带入了后续运单或签收")
            require(send(BASE + "/orders/CO-1001?as_of=2026-09-15", token=fixture.a)[0] == 404, "在建立之前读到了订单")
            require(send(BASE + "/orders/CO-1001?as_of=2026-11-22", token=fixture.a)[0] == 400, "超出演示日期的历史读被接受")
            require(send(BASE + "/orders/CO-1002?as_of=2026-11-20", token=fixture.a) ==
                    send(BASE + "/orders/CO-9999?as_of=2026-11-20", token=fixture.a), "历史端点泄漏其他顾客的订单")

        def catalog():
            encoded = urlencode({"category": "读卡器", "limit": 1, "max_price_cents": 8000})
            code, response = send(BASE + "/catalog?" + encoded)
            require(code == 200 and response["total"] == 2 and len(response["items"]) == 1, "目录过滤或分页无效")
            code, second = send(BASE + "/catalog?" + encoded + "&offset=1")
            require(code == 200 and second["items"][0]["id"] != response["items"][0]["id"], "分页重复")
            require(send(BASE + "/catalog?limit=1&limit=2")[0] == 400, "重复筛选未被拒绝")
            require(send(BASE + "/catalog?limit=0")[0] == 400, "无效页长未被拒绝")

        def compatibility():
            code, mismatch = send(BASE + "/compatibility", {"product_id": "SKU011", "device_connector": "USB-C"})
            require(code == 200 and mismatch["compatibility"]["verdict"] == "incompatible", "不同物理口被视为直连")
            code, unsupported = send(BASE + "/compatibility", {"product_id": "SKU012", "device_connector": "USB-C",
                                                                   "protocol": "Thunderbolt 4"})
            require(code == 200 and unsupported["compatibility"]["verdict"] in {"unknown", "incompatible"},
                    "同物理口被误推断为雷电兼容")
            body = {"product_id": "SKU010", "device_connector": "USB-C", "protocol": "DP Alt Mode"}
            require(send(BASE + "/compatibility", body)[1]["compatibility"]["verdict"] == "unknown",
                    "缺设备证据时提前判断兼容")
            require(send(BASE + "/compatibility", {**body, "device_protocols": ["DP Alt Mode"]})[1]
                    ["compatibility"]["verdict"] == "compatible", "设备与商品双侧证据都在时未确认兼容")

        def quote_rules():
            code, result = send(QUOTE, intake, token=fixture.a)
            eligible = result["quote"]
            require(code == 200 and eligible["eligible"] is True and eligible["refund_cents"] == 4650,
                    "窗口第十天应适用 v2 并按实付单价")
            require(eligible["deadline"] == "2026-11-21", "签收窗口边界错误")
            cases = [(fixture.a, {**intake, "opened": True}),
                     (fixture.a, {**intake, "order_id": "CO-1001"}),
                     (fixture.b, {**intake, "order_id": "CO-1004"}),
                     (fixture.b, {**intake, "order_id": "CO-1008"})]
            for owner, details in cases:
                code, denied = send(QUOTE, details, token=owner)
                require(code == 200 and denied["quote"]["eligible"] is False, "资格入口接受了不适用情形")
            require(send(QUOTE, {**intake, "as_of": "2026-11-11"}, token=fixture.a)[0] == 400, "客户可指定办理时间")
            require(send(QUOTE, intake, token=fixture.b)[0] == 404, "其他客户可报价")

        def create_once():
            payload = {**intake, "request_id": "return-one"}
            with ThreadPoolExecutor(max_workers=4) as pool:
                replays = list(pool.map(lambda _: send(SALES, payload, token=fixture.a), range(8)))
            require(sorted(code for code, _ in replays) == [200] * 7 + [201], "相同请求并发不能准确去重")
            claims = [row["claim"] for _, row in replays]
            require(len({claim["id"] for claim in claims}) == 1 and claims[0]["status"] == "submitted", "申请未处于待审状态")
            require(send(SALES, {**payload, "reason": "异文重放"}, token=fixture.a)[0] == 409, "异文幂等重放未被拒绝")
            committed["first"] = claims[0]
            require(send(f"{SALES}/{claims[0]['id']}", token=fixture.b)[0] == 404, "他人可查申请")

        def hold_quantity():
            with ThreadPoolExecutor(max_workers=2) as pool:
                replies = list(pool.map(lambda _: post_claim(), range(2)))
            require(sorted(code for code, _ in replies) == [201, 409], "并发申请占用了同一件")
            claim = next(response["claim"] for code, response in replies if code == 201)
            require(send(QUOTE, intake, token=fixture.a)[1]["quote"]["available_quantity"] == 0, "待审数量未保留")
            cancelled = {"expected_revision": claim["revision"], "request_id": "customer-cancel"}
            require(send(f"{SALES}/{claim['id']}/cancel", cancelled, token=fixture.b)[0] == 404, "他人可撤销申请")
            c1 = send(f"{SALES}/{claim['id']}/cancel", cancelled, token=fixture.a)
            c2 = send(f"{SALES}/{claim['id']}/cancel", cancelled, token=fixture.a)
            require(c1 == c2 and c1[1]["claim"]["status"] == "cancelled", "撤销不能安全重试")
            code, fresh = post_claim()
            require(code == 201, "撤销没有释放数量")
            committed["second"] = fresh["claim"]

        def stages_and_settlement():
            claim = committed["first"]
            require(step(claim, "complete")[0] == 409, "跳过审核/收货造成款项完成")
            wrong_role = send(f"{OPERATIONS}/{claim['id']}/transition",
                              {"action": "approve", "expected_revision": 1, "note": "测试"}, token=fixture.a)
            require(wrong_role[0] == 403, "顾客令牌可使用值班权限")
            wrong_origin = send(f"{OPERATIONS}/{claim['id']}/transition",
                                {"action": "approve", "expected_revision": 1, "note": "测试"},
                                operator=True, origin="https://unrelated.invalid")
            require(wrong_origin[0] == 403, "跨站可操作售后")
            code, result = step(claim, "approve")
            approved = result["claim"]
            require(code == 200 and approved["status"] == "approved" and approved["revision"] > claim["revision"], "审核未保存")
            require(step(claim, "receive")[0] == 409, "过期版本写入未被拒绝")
            require(step(approved, "complete")[0] == 409, "未收货可完成退款")
            code, result = step(approved, "receive")
            received = result["claim"]
            require(code == 200 and received["status"] == "received", "收货未入账")
            payload = {"action": "complete", "expected_revision": received["revision"],
                       "request_id": "first-refund", "note": "模拟结算"}
            done = send(f"{OPERATIONS}/{claim['id']}/transition", payload, operator=True)
            again = send(f"{OPERATIONS}/{claim['id']}/transition", payload, operator=True)
            require(done == again and done[0] == 200, "重复结算写入或请求回复不一致")
            final = done[1]["claim"]
            require(final["status"] == "completed" and final["refund_cents"] == 4650, "精确实付退款未完成")
            require(len(final["timeline"]) == 4, "审核、收货或模拟结算时间线缺失")
            require(len(final["ledger"]) == 1 and final["ledger"][0]["kind"] == "refund"
                    and final["ledger"][0]["amount_cents"] == 4650
                    and final["ledger"][0]["mode"] == "local_demo", "账本没有一笔一致的本地模拟退款")
            committed["first"] = final

        def cumulative_refund():
            claim = committed["second"]
            for action in ("approve", "receive", "flag_dispute"):
                code, result = step(claim, action)
                require(code == 200, "第二个单位未能继续处理")
                claim = result["claim"]
            code, orders = send(BASE + "/orders/CO-1007/service", token=fixture.a)
            require(code == 200 and orders["service"]["after_sales"]["active_count"] == 1,
                    "待查验的退货未计入处理中")
            require(step(claim, "complete")[0] == 409 and post_claim()[0] == 409,
                    "争议期间可结算或重复占用")
            code, result = step(claim, "clear_dispute")
            require(code == 200 and result["claim"]["status"] == "received", "争议核实后未恢复收货")
            code, result = step(result["claim"], "complete")
            require(code == 200 and result["claim"]["status"] == "completed", "争议消除后未完成结算")
            claim = result["claim"]
            committed["second"] = claim
            require(claim["refund_cents"] + committed["first"]["refund_cents"] == 9300, "两件累计超过或少于订单实付")
            require(post_claim()[0] == 409, "完成后可重复申请已占用数量")

        def exchange_proof():
            request = {**intake, "order_id": "CO-1002", "kind": "exchange", "opened": True}
            require(send(QUOTE, {**request, "quality_verified": True}, token=fixture.b)[0] == 400,
                    "顾客可伪造质量核验")
            code, response = post_claim(request, fixture.b)
            require(code == 201, "质量换货未能提交申请")
            claim = response["claim"]
            require(step(claim, "approve")[0] in (400, 409), "质量换货未核实即可通过")
            code, response = step(claim, "approve", quality_verified=True)
            require(code == 200 and response["claim"]["status"] == "approved", "核实后仍不能批准换货")
            code, response = step(response["claim"], "receive")
            require(code == 200 and step(response["claim"], "complete")[0] == 409, "原件入库即可误结换货")
            code, response = step(response["claim"], "dispatch_replacement", carrier="模拟物流", tracking="DEMO-EX1002")
            require(code == 200 and response["claim"]["status"] == "replacement_shipped"
                    and not response["claim"]["ledger"], "换发件在途状态或账本错误")
            code, response = step(response["claim"], "confirm_replacement_delivery", delivery_confirmed=True)
            require(code == 200 and response["claim"]["status"] == "completed"
                    and response["claim"]["ledger"][0]["amount_cents"] == 0, "签收换发件的结案或账本错误")

        def service_summary():
            code, response = send(BASE + "/orders/CO-1007/service", token=fixture.a)
            summary = response["service"]
            require(code == 200 and summary["payment"]["mock_refunded_cents"] == 9300
                    and summary["payment"]["net_paid_cents"] == 0 and summary["after_sales"]["completed_count"] == 2,
                    "汇总的净付款或退款没有以完成状态计算")
            require("银行到账状态未知" in summary["payment"]["basis"], "模拟汇总承诺真实银行到账")
            code, response = send(BASE + "/orders/CO-1002/service", token=fixture.b)
            require(code == 200 and response["service"]["payment"]["mock_refunded_cents"] == 0, "换货被错误计入退款")
            code, response = send(BASE + "/orders/CO-1008/service", token=fixture.b)
            require(code == 200 and not response["service"]["invoice"]["can_request"], "未付款却返回开票资格")
            require(send(BASE + "/orders/CO-1007/service", token=fixture.b)[0] == 404, "汇总页泄漏他人订单")

        def chat_grounding():
            code, response = send(BASE + "/chat", {"question": "查 CO-1004 的物流"}, token=fixture.b)
            require(code == 200 and response["facts"]["status"] == "运输中" and response["facts"]["events"], "私有查单无真实节点")
            require(send(BASE + "/chat", {"question": "查 CO-1004 的物流"}, token=fixture.a)[0] == 404, "聊天泄露他人订单")
            code, response = send(BASE + "/chat", {"question": "CO-1007 的退款到账了吗？"}, token=fixture.a)
            require(code == 200 and {row["id"] for row in response["facts"]["claims"]} >= {
                committed["first"]["id"], committed["second"]["id"]}, "售后问答没有引用自己的操作事实")
            require("已到账" not in response["text"], "本地账本被冒充为银行到账")
            code, response = send(BASE + "/chat", {"question": "CO-1001 的付款状态", "as_of": "2026-09-16"}, token=fixture.a)
            require(code == 200 and response["facts"]["paid"] is False and response["source"]["as_of"] == "2026-09-16",
                    "订单问答使用了错误的快照")
            code, response = send(BASE + "/chat", {"question": "二零二六年九月十六日，CO-1001 付款了吗"}, token=fixture.a)
            require(code == 200 and response["facts"]["paid"] is False, "中文日期被忽略成当前订单")
            code, response = send(BASE + "/chat", {"question": "2026年9月16日，CO-1001 有没有付款",
                                                     "as_of": "2026-09-17"}, token=fixture.a)
            require(code == 200 and response["action"] == "clarify" and "as_of" in response["missing"],
                    "互相矛盾的两个日期没有先确认")
            code, public = send("/api/chat", {"messages": [{"role": "user", "content": "查 CO-1007 的订单"}]})
            require(code == 200 and not public.get("order"), "旧演示接口绕过业务归属")

        def guidance_entrypoints():
            def guest(question, context=None):
                return send("/api/chat", {"messages": [{"role": "user", "content": question}],
                                          "context": context or {}})

            question = "杉堤狗背带，胸围54厘米选哪个码？"
            for path, response in (("guest", guest(question)),
                                   ("customer", send(BASE + "/chat", {"question": question}, token=fixture.b)),
                                   ("guidance", send(BASE + "/guidance", {"question": question}))):
                code, reply = response
                require(code == 200 and reply["action"] == "answer" and "中号" in reply["text"], path + " 未路由胸背尺码")
                refs = reply.get("citations") or reply["evidence"]
                require(refs[0]["id"] == "GD-HARNESS/fit", path + " 引用了其他商品")
                code, source = send("/api/evidence?" + urlencode({"id": refs[0]["id"], "version": refs[0]["version"]}))
                require(code == 200 and "中号" in source["body"], path + " 引用无法回查原文")
            code, reply = guest("杉堤狗背带怎么选尺码？")
            require(code == 200 and reply["action"] == "clarify" and "guidance_product_id" in reply["context"],
                    "会话未保留已确认商品")
            code, continued = guest("54厘米", reply["context"])
            require(code == 200 and "中号" in continued["text"], "用户补了尺寸仍没有沿用已确认的商品")
            code, wrong = guest("晴栈 LX-900 升降椅，我体重90公斤，能坐吗？",
                                {"guidance_product_id": "GD-CHAIR"})
            require(code == 200 and wrong["action"] == "clarify" and not wrong["citations"], "错误型号得到确定承重答案")
            code, generic = guest("衣服怎样选尺码？")
            require(code == 200 and generic["action"] == "clarify" and not generic["citations"], "泛称触发了确定尺码")
            question = "晴栈升降椅，我哥90公斤，我爸能坐吗？"
            code, different_person = guest(question)
            require(code == 200 and different_person["action"] == "clarify" and not different_person["facts"],
                    "把甲的体重套给乙")
            code, different_person = send(BASE + "/chat", {"question": question}, token=fixture.b)
            require(code == 200 and different_person["action"] == "clarify" and "load_kg" not in different_person["slots"],
                    "登录聊天把甲的体重套给乙")
            variant = "昼岩电水壶迷你旅行版，听说换了小内胆，它能烧1.4升吗？"
            code, wrong_variant = guest(variant)
            require(code == 200 and wrong_variant["action"] == "clarify" and not wrong_variant["citations"],
                    "用标准款容量判断未入库的变体")
            code, listing = send(BASE + "/catalog?" + urlencode({"q": "狗背带"}))
            require(code == 200 and {item["product_id"] for item in listing["guidance_items"]} == {"GD-HARNESS"},
                    "商品入口遗漏指导档案")

        def compound_order_question():
            question = {"question": "CO-1007 签收了没有，实付多少，还能开发票么？"}
            code, reply = send(BASE + "/chat", question, token=fixture.a)
            require(code == 200 and {item["topic"] for item in reply["parts"]} == {"shipping", "payment", "invoice"},
                    "复合订单咨询漏答或误分")
            require(reply["facts"]["status"] == "已签收" and reply["facts"]["paid_cents"] == 9300
                    and reply["facts"]["invoice_eligible"] is True, "复合问答跨订单串了记录")
            require(send(BASE + "/chat", question, token=fixture.b)[0] == 404, "复合问答绕过订单归属")
            wide = {"question": "ＣＯ－１００７ 的实付是多少？"}
            code, reply = send(BASE + "/chat", wide, token=fixture.a)
            require(code == 200 and reply["facts"]["paid_cents"] == 9300, "全角订单号无法识别")
            require(send(BASE + "/chat", wide, token=fixture.b)[0] == 404, "全角订单号绕过校验")
            code, reply = send(BASE + "/chat", {"question": "CO-1007 查一下退款状态，再帮我改地址"}, token=fixture.a)
            require(code == 200 and {item["topic"]: item["action"] for item in reply["parts"]} ==
                    {"after_sales": "answer", "order_change": "uncovered"}, "退款和写入意图未分别处理")

        def private_order_handoff():
            path = BASE + "/support/tickets"
            code, plan = send(BASE + "/chat", {"question": "想给 CO-1007 改收货地址"}, token=fixture.a)
            require(code == 200 and plan["next_action"] == {"kind": "order_handoff", "order_id": "CO-1007"},
                    "需要人工核对的问题没有入口")
            require(send(path, token=fixture.a) == (200, {"tickets": []}), "咨询自动创建工单")
            data = {"order_id": "CO-1007", "request_id": "address-change", "summary": "请求值班核对地址修改条件",
                    "confirmed": True}
            require(send(path, {**data, "confirmed": False}, token=fixture.a)[0] == 400, "未确认就建单")
            require(send(path, data, token=fixture.b)[0] == 404, "他人可替私单建单")
            code, first = send(path, data, token=fixture.a)
            require(code == 201 and send(path, data, token=fixture.a) == (200, first), "工单重试重复建单")
            ticket = first["ticket"]
            require(ticket["order_id"] == "CO-1007" and ticket["product_id"], "工单未绑定订单和商品")
            require(send(path, {**data, "summary": "替换总结"}, token=fixture.a)[0] == 409, "异文重试被接受")
            require(send(path, token=fixture.b) == (200, {"tickets": []}), "其他顾客可读取工单")
            plain = fixture.request(url, "/api/support/tickets", visitor=secrets.token_hex(16))
            require(plain == (200, {"tickets": []}), "访客接口暴露私有工单")
            cancel = path + "/" + ticket["id"] + "/cancel"
            require(send(cancel, {}, token=fixture.b)[0] == 404, "其他顾客可撤销工单")
            require(send("/api/operator/tickets", operator=True)[1]["tickets"][0]["id"] == ticket["id"], "值班无工单")
            code, updated = send("/api/operator/resolve", {"id": ticket["id"], "message": "已核对，请联系值班确认"},
                                 operator=True)
            require(code == 200 and updated["ticket"]["status"] == "resolved", "值班回执未写入")
            code, customer = send(path, token=fixture.a)
            customer_ticket = {**updated["ticket"], "product_ids": ticket["product_ids"]}
            require(code == 200 and customer["tickets"] == [customer_ticket], "顾客看不到自己的处理结果")
            require(send(cancel, {}, token=fixture.a)[0] == 409, "已办工单被撤销")
            code, queued = send(path, {**data, "request_id": "address-followup"}, token=fixture.a)
            require(code == 201, "独立的新请求没有创建")
            cancel = path + "/" + queued["ticket"]["id"] + "/cancel"
            code, cancelled = send(cancel, {}, token=fixture.a)
            require(code == 200 and cancelled["ticket"]["status"] == "cancelled", "顾客无法撤销待处理工单")
            committed["private_ticket"] = customer_ticket

        def revoke():
            require(send(BASE + "/session", token=fixture.to_revoke)[0] == 200, "签发会话不可用")
            require(send(BASE + "/session/revoke", {}, token=fixture.to_revoke)[0] == 200, "会话撤销失败")
            require(send(BASE + "/orders", token=fixture.to_revoke)[0] == 401, "撤销后仍可访问")
            require(send(BASE + "/orders", token=fixture.a)[0] == 200, "注销单会话连带注销其他设备")

        for test in (order_ownership, historical_snapshot, catalog, compatibility, quote_rules, create_once,
                     hold_quantity, stages_and_settlement, cumulative_refund, exchange_proof, service_summary,
                     chat_grounding, guidance_entrypoints, compound_order_question, private_order_handoff, revoke):
            checks.try_case(test.__name__, test)

    with fixture.running() as url:
        def restart():
            code, response = fixture.request(url, f"{SALES}/{committed['first']['id']}", token=fixture.a)
            require(code == 200 and response["claim"] == committed["first"], "新进程读取的结算状态或证据改变")
            code, response = fixture.request(url, BASE + "/support/tickets", token=fixture.a)
            require(code == 200 and committed["private_ticket"] in response["tickets"], "工单回执未跨重启恢复")
            require(fixture.request(url, BASE + "/orders", token=fixture.to_revoke)[0] == 401, "重启后失效会话复活")

        checks.try_case("restart_and_audit", restart)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    checks = Checks()
    with tempfile.TemporaryDirectory(prefix="shopfaq-backend-", dir=ROOT.parent) as scratch:
        run(checks, Fixture(scratch))
    rows = checks.results
    passed = sum(row["passed"] for row in rows)
    report = {"label": "隔离业务后端实测", "created_at": datetime.now(timezone.utc).isoformat(),
              "cases": len(rows), "passed": passed, "metrics": {"后端场景": f"{passed}/{len(rows)}"},
              "mode": {"hardware": "本地", "scorer_device": "cpu", "router": "rules"},
              "per_case": rows, "failures": [row for row in rows if not row["passed"]]}
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))
    return 0 if passed == len(rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
