"""Run local customer-journey checks without opening the sealed evaluation set."""

import argparse
import json
import os
import secrets
import sys
import tempfile
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parent
REFERENCE = "2026-11-21"


class Checks:
    def __init__(self):
        self.results = []

    def try_case(self, label, test):
        try:
            test()
        except (AssertionError, KeyError, TypeError, ValueError) as exc:
            self.results.append({"id": label, "passed": False, "reason": str(exc)})
        else:
            self.results.append({"id": label, "passed": True})


def require(condition, detail):
    if not condition:
        raise AssertionError(detail)


def user(text):
    return {"role": "user", "content": text}


def assistant(response):
    return {"role": "assistant", "content": response["text"]}


def part(response, topic):
    return next((value for value in response["parts"] if value["topic"] == topic), {})


def dialogue_checks(checks, engine_dir, extended):
    sys.path.insert(0, str(engine_dir))
    from engine import Shop

    shop = Shop()

    def ask(text, **context):
        return shop.resolve([user(text)], {"as_of": REFERENCE, **context})

    def mixed_subjects():
        response = ask("请查 ORD001 的物流。轻舟65W充电器的保修期是多久？")
        require(part(response, "order").get("facts", {}).get("status") == "已签收", "物流分问或状态缺失")
        require(part(response, "warranty").get("facts", {}).get("months") == 24, "独立保修分问缺失")

    def partial_support():
        response = ask("轻舟65W充电器多少钱？另外可以免费上门安装吗？")
        require(part(response, "price").get("facts", {}).get("price_cents") == 12900, "报价错误")
        require(any(row["action"] == "uncovered" for row in response["parts"]), "未录入的承诺需单独处理")

    def family_choices():
        response = ask("我改看山岚音箱，多少钱？", product_id="SKU001")
        require(response["action"] == "clarify" and "product_id" in response["missing"], "同系列不得用上一个商品代答")
        offered = response.get("next_actions", [])
        require(any("便携" in item["label"] for item in offered) and any("桌面" in item["label"] for item in offered),
                "型号追问需要同时提供两个可执行候选")

    def condition_continuation():
        question = "我昨天签收，还没拆封，能退货吗？"
        first = ask(question)
        require(first["action"] == "clarify" and "product_id" in first["missing"], "退货需先确认商品")
        second = shop.resolve([user(question), assistant(first), user("远帆标准读卡器")], first["context"])
        require(second["action"] == "answer" and part(second, "return").get("facts", {}).get("eligible") is True,
                "首次补型号应保留签收日与未拆封条件")

    def scoped_history():
        response = ask("2026年9月17日，ORD001 的订单状态是什么？")
        order = response.get("order") or {}
        require(order.get("id") == "ORD001", "明确查单应返回真实订单卡")
        require(order.get("as_of") == "2026-09-17", "卡片需记录正确截止日")
        require(order.get("tracking") is None and [event["status"] for event in order["events"]] == ["待发货"],
                "卡片混入后续物流或缺少截止日状态")

    def model_port():
        response = ask("青柠有线耳机的接口是什么？")
        matching = [row for row in response["parts"] if row["facts"].get("connector") == "3.5mm"]
        require(bool(matching), "接口要从商品资料获得")
        require(any(ref["id"] == "SKU003" for row in matching for ref in row["citations"]), "缺少商品来源")

    def order_version():
        earlier = ask("多久发货？", as_of="2026-09-30")
        later = ask("多久发货？", as_of="2026-10-01")
        require(earlier["facts"]["dispatch_hours"] == 48 and later["facts"]["dispatch_hours"] == 24,
                "版本切换日期的答复错误")
        require(earlier["citations"][0]["version"] == "v1" and later["citations"][0]["version"] == "v2",
                "换版时引用错配")

    def comparison():
        response = ask("对比远帆标准读卡器和远帆双槽读卡器多少钱。")
        require(response["facts"].get("prices") == {"SKU011": 4900, "SKU012": 7900},
                "比较报价需要覆盖两个型号")

    def no_fake_refund():
        response = ask("帮我看看 ORD007 的退款是不是已经到账？")
        eligible = part(response, "refund")
        require(response["action"] == "uncovered" or eligible.get("action") in {"uncovered", "clarify"},
                "个人退款是否到账不得用通用退款时限代答")

    for check in (mixed_subjects, partial_support, family_choices, condition_continuation, scoped_history,
                  model_port, order_version, comparison, no_fake_refund):
        checks.try_case(check.__name__, check)

    if not extended:
        return

    def multiple_historical_orders():
        response = ask("2026年9月17日ORD001 的状态？顺便2026年11月21日再查ORD008。")
        cards = [entry["order"] for entry in response["parts"] if entry.get("order")]
        require([(card["id"], card["as_of"], card["status"]) for card in cards] == [
            ("ORD001", "2026-09-17", "待发货"), ("ORD008", REFERENCE, "运输中"),
        ], "两个订单必须分别使用其分问日期")
        require(cards[0]["tracking"] is None and cards[1]["tracking"] == "SIM00000008", "订单运单相互串用")
        response = ask("ORD001 和 ORD008 的物流状态分别是什么？")
        require(len([entry for entry in response["parts"] if entry.get("order")]) == 2, "多订单只回答了其中一笔")

    def withdrawn_question_and_order_conflict():
        response = ask("不要查 ORD001 的物流了，我想问青柠有线耳机多少钱？")
        require(response["facts"]["price_cents"] == 6900 and not any(
            entry.get("order") or entry["topic"] == "order" for entry in response["parts"]
        ), "已经撤回的查单不应执行")
        response = ask("ORD007 那个耳机可以退吗？")
        require(response["action"] == "clarify" and len(response.get("next_actions", [])) >= 2,
                "订单与商品冲突时需要明确澄清")
        response = ask("不是问退款要多久，只想知道 ORD007 是不是真的已经退款了。")
        require(len(response["parts"]) == 1 and response["action"] == "uncovered",
                "用户明确指定的退款状态被误答成通用到账政策")

    checks.try_case("multiple_historical_orders", multiple_historical_orders)
    checks.try_case("withdrawn_question_and_order_conflict", withdrawn_question_and_order_conflict)

    def change_address_handoff():
        response = ask("我想修改 ORD007 的收件地址，可以帮我操作吗？")
        require(response["action"] == "uncovered" and response.get("handoff", {}).get("summary"),
                "修改收件地址需要明确转工单并给出可编辑摘要")
        require(response["context"].get("order_id") == "ORD007", "建议工单缺少用户明确提供的模拟单号")
        require(not any(row.get("order") or row["topic"] == "order" for row in response["parts"]),
                "改地址请求展示了无关物流")
        mixed = ask("我想修改 ORD007 的收件地址，可以帮我操作吗？另外查 ORD008 的物流。")
        handoff = next((row["handoff"] for row in mixed["parts"] if row.get("handoff")), {})
        require(handoff.get("order_id") == "ORD007" and any(
            row.get("order", {}).get("id") == "ORD008" for row in mixed["parts"]
        ), "两个分问的建议工单与物流查询串用了单号")

    checks.try_case("change_address_handoff", change_address_handoff)


class LocalHTTP:
    def __init__(self, root, database, operator_key=None):
        self.root = root
        self.database = database
        self.operator_key = operator_key

    def __enter__(self):
        command = [sys.executable, "-X", "utf8", str(self.root / "server.py"), "--port", "0",
                   "--support-db", str(self.database)]
        env = os.environ.copy()
        env.pop("SHOPFAQ_OPERATOR_KEY", None)
        if self.operator_key:
            env["SHOPFAQ_OPERATOR_KEY"] = self.operator_key
            command.append("--operator-ui")
        self.process = subprocess.Popen(command, env=env, cwd=self.root, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, encoding="utf-8")
        line = self.process.stdout.readline().strip()
        if not line.startswith("Local portal http://127.0.0.1:"):
            self.__exit__(None, None, None)
            raise RuntimeError(f"本地服务未成功启动 {line!r}")
        self.base = line.split()[-1]
        return self

    def __exit__(self, *args):
        if self.process.poll() is None:
            self.process.terminate()
            self.process.wait(timeout=10)
        self.process.stdout.close()

    def request(self, path, data=None, visitor=None, origin=None, operator=None):
        headers = {}
        if visitor:
            headers["X-ShopFAQ-Visitor"] = visitor
        if origin:
            headers["Origin"] = origin
        if operator:
            headers["X-ShopFAQ-Operator"] = operator
        body = None
        if data is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        request = Request(self.base + path, data=body, headers=headers)
        try:
            with urlopen(request, timeout=10) as response:
                return response.status, json.load(response)
        except HTTPError as exc:
            return exc.code, json.load(exc)


def http_checks(checks, scratch):
    visitor = secrets.token_hex(16)
    other = secrets.token_hex(16)
    visitor_path = "/api/support/tickets"
    payload = {"request_id": secrets.token_hex(16), "topic": "returns",
               "summary": "模拟咨询：请协助复核电商订单退货条件。",
               "product_id": "SKU011", "order_id": "ORD007"}
    committed = {}
    database = Path(scratch) / "support-test.sqlite3"

    with LocalHTTP(ROOT, database) as api:
        def api_chat():
            result, data = api.request("/api/chat", {"messages": [user("查一下 ORD007 物流")]})
            require(result == 200 and data["facts"]["status"] == "已签收", "真实 HTTP 查单失败")
            require(data["order"]["events"][-1]["date"] == "2026-11-11", "收货时间线未由服务器返回")

        def idempotency():
            with ThreadPoolExecutor(max_workers=5) as pool:
                replies = list(pool.map(lambda _: api.request(visitor_path, payload, visitor), range(8)))
            require(all(status in (200, 201) for status, _ in replies), "并发重复提交中有未成功请求")
            ids = {data["ticket"]["id"] for _, data in replies}
            require(len(ids) == 1, "同次提交产生了多张工单")
            committed["id"] = ids.pop()
            status, _ = api.request(visitor_path, {**payload, "summary": "模拟咨询：与原工单不同的事项。"}, visitor)
            require(status == 409, "同请求标识的不同内容必须明确拒绝")

        def private_list():
            status, result = api.request(visitor_path, visitor=other)
            require(status == 200 and result["tickets"] == [], "不同访客看到了本访客工单")
            status, _ = api.request("/api/support/cancel", {"id": committed["id"]}, other)
            require(status == 404, "其他访客可探测或撤销当前工单")

        def validate_order():
            status, _ = api.request(visitor_path, {**payload, "request_id": secrets.token_hex(16), "product_id": "SKU001"}, visitor)
            require(400 <= status < 500, "订单借用了另一商品标识")

        def prevent_cross_site_write():
            status, _ = api.request(visitor_path, {**payload, "request_id": secrets.token_hex(16)},
                                    visitor, origin="https://unrelated.invalid")
            require(status == 403, "非同源写入未拒绝")

        def cancel_twice():
            states = [api.request("/api/support/cancel", {"id": committed["id"]}, visitor) for _ in range(2)]
            require(all(status == 200 and data["ticket"]["status"] == "cancelled" for status, data in states),
                    "撤销请求不可安全重放")
            require(states[0][1]["ticket"]["updated_at"] == states[1][1]["ticket"]["updated_at"],
                    "重放撤销不应修改终态时间")

        for check in (api_chat, idempotency, private_list, validate_order, prevent_cross_site_write, cancel_twice):
            checks.try_case(check.__name__, check)

    with LocalHTTP(ROOT, database) as restarted:
        def restart():
            status, result = restarted.request(visitor_path, visitor=visitor)
            require(status == 200 and len(result["tickets"]) == 1, "重启后工单丢失或重复")
            ticket = result["tickets"][0]
            require(ticket["id"] == committed["id"] and ticket["status"] == "cancelled", "重启后工单身份或状态变化")

        checks.try_case("restart_persistence", restart)

        def operator_completion():
            _, result = restarted.request(visitor_path, {
                **payload, "request_id": secrets.token_hex(16), "summary": "模拟咨询：跟进另一张待处理工单。",
            }, visitor)
            resolved_id = result["ticket"]["id"]
            command = [sys.executable, "-X", "utf8", str(ROOT / "support_cli.py"), "--db", str(database),
                       "resolve", resolved_id]
            resolution = "演示处理结果：请按所引用的店铺条款提交材料。"
            success = subprocess.run([*command, "--message", resolution], capture_output=True, text=True,
                                     encoding="utf-8", timeout=10)
            require(success.returncode == 0, "本机处理写入失败")
            _, result = restarted.request(visitor_path, visitor=visitor)
            item = next(ticket for ticket in result["tickets"] if ticket["id"] == resolved_id)
            require(item["status"] == "resolved" and item["resolution"] == resolution, "顾客无法看到真实处理结果")
            status, _ = restarted.request("/api/support/cancel", {"id": resolved_id}, visitor)
            require(status == 409, "完成工单可被撤销")
            duplicate = subprocess.run([*command, "--message", resolution], capture_output=True,
                                       encoding="utf-8", timeout=10)
            require(duplicate.returncode == 0, "同一处理结果应允许幂等恢复")
            overwrite = subprocess.run([*command, "--message", "模拟新结果"], capture_output=True,
                                       encoding="utf-8", timeout=10)
            require(overwrite.returncode != 0, "操作员重复处理覆盖了既有终态")

        checks.try_case("operator_completion", operator_completion)

        def linked_followup():
            _, result = restarted.request(visitor_path, visitor=visitor)
            parent = next(ticket for ticket in result["tickets"] if ticket["status"] == "resolved")
            review = {"request_id": secrets.token_hex(16), "summary": "模拟咨询：对处理结果补充材料。",
                      "parent_id": parent["id"]}
            status, _ = restarted.request(visitor_path, review, other)
            require(status == 404, "其他访客可在本访客工单下建立复核单")
            first_status, result = restarted.request(visitor_path, review, visitor)
            repeat_status, repeated = restarted.request(visitor_path, review, visitor)
            child = result["ticket"]
            require(first_status == 201 and repeat_status == 200 and child["id"] == repeated["ticket"]["id"],
                    "同次复核产生重复工单")
            require(child["parent_id"] == parent["id"] and child["order_id"] == parent["order_id"]
                    and child["status"] == "queued", "复核未沿用正确的关联")
            _, result = restarted.request(visitor_path, visitor=visitor)
            same = next(ticket for ticket in result["tickets"] if ticket["id"] == parent["id"])
            require(same == parent, "复核写入修改了既有处理结果")
            committed["child_id"] = child["id"]

        checks.try_case("linked_followup", linked_followup)

        def operator_disabled():
            status, _ = restarted.request("/api/operator/tickets?status=queued")
            require(status == 404, "未启用时开放了操作员接口")

        checks.try_case("operator_disabled_by_default", operator_disabled)

    operator_key = secrets.token_hex(32)
    with LocalHTTP(ROOT, database, operator_key=operator_key) as enabled:
        def operator_role():
            status, _ = enabled.request("/api/operator/tickets?status=queued", visitor=visitor)
            require(status in (401, 403), "顾客标识可以替代操作员凭证")
            status, _ = enabled.request("/api/operator/tickets?status=queued", operator=secrets.token_hex(32))
            require(status in (401, 403), "错误的操作员凭证被接受")
            status, entries = enabled.request("/api/operator/tickets?status=queued", operator=operator_key)
            require(status == 200 and any(ticket["id"] == committed["child_id"] for ticket in entries["tickets"]),
                    "操作员看不到真实待处理队列")

        def operator_http():
            resolution = "演示复核：已经将新增材料和历史结果一起留档。"
            request = {"id": committed["child_id"], "message": resolution}
            status, _ = enabled.request("/api/operator/resolve", request, operator=operator_key,
                                        origin="https://unrelated.invalid")
            require(status == 403, "跨站操作员写入未拒绝")
            status, _ = enabled.request("/api/operator/resolve", request, operator=operator_key)
            require(status == 200, "操作员 HTTP 处理失败")
            _, result = enabled.request(visitor_path, visitor=visitor)
            item = next(ticket for ticket in result["tickets"] if ticket["id"] == committed["child_id"])
            require(item["status"] == "resolved" and item["resolution"] == resolution,
                    "操作员 HTTP 处理结果未显示在顾客账户")

        checks.try_case("operator_role_verification", operator_role)
        checks.try_case("operator_http_completion", operator_http)

        def restore_operations_snapshot():
            backup = Path(scratch) / "support-snapshot.sqlite3"
            cli = [sys.executable, "-X", "utf8", str(ROOT / "support_cli.py"), "--db"]
            saved = subprocess.run([*cli, str(database), "backup", str(backup)], capture_output=True,
                                   encoding="utf-8", timeout=10)
            require(saved.returncode == 0 and backup.is_file(), "未生成可使用的 SQLite 副本")
            lookup = subprocess.run([*cli, str(backup), "show", committed["child_id"]],
                                    capture_output=True, encoding="utf-8", timeout=10)
            require(lookup.returncode == 0, "备份副本无法读取已处理工单")
            restored = json.loads(lookup.stdout)["ticket"]
            require(restored["status"] == "resolved" and restored["parent_id"] and restored["resolution"],
                    "备份丢失了终态、原工单关联或处理说明")
            repeat = subprocess.run([*cli, str(database), "backup", str(backup)], capture_output=True,
                                    encoding="utf-8", timeout=10)
            require(repeat.returncode != 0, "备份流程覆盖了现有文件")

        checks.try_case("restore_operations_snapshot", restore_operations_snapshot)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine-dir", default=ROOT, type=Path)
    parser.add_argument("--dialogue-only", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    checks = Checks()
    dialogue_checks(checks, args.engine_dir.resolve(), not args.dialogue_only)
    if not args.dialogue_only:
        with tempfile.TemporaryDirectory(prefix="shopfaq-journey-", dir=ROOT.parent) as scratch:
            http_checks(checks, scratch)
    results = checks.results
    passed = sum(result["passed"] for result in results)
    report = {"label": "第二版真实业务流程", "created_at": datetime.now(timezone.utc).isoformat(),
              "cases": len(results), "passed": passed,
              "mode": {"hardware": "本地", "scorer_device": "cpu", "router": "rules"},
              "metrics": {"场景通过数": f"{passed}/{len(results)}"},
              "failures": [result for result in results if not result["passed"]], "per_case": results}
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
