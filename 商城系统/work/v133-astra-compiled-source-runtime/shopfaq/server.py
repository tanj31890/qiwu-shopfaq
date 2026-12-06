"""Local HTTP entry point for the demo and GPU-backed workstation."""

import argparse
import hmac
import json
import mimetypes
import os
import sqlite3
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from commerce_api import PREFIX as COMMERCE_PREFIX, CommerceAPI
from commerce_errors import CommerceError
from engine import ROOT, Shop
from models import LocalRouter, LocalScores
from support import DEFAULT_DB, SupportError, Tickets, parse_create, ticket_number, visitor_hash

SUGGESTIONS = ["这款商品多少钱？", "未拆封还能退吗？", "多久发货？", "查一下模拟订单"]


def chat_inputs(payload):
    if not isinstance(payload, dict) or payload.keys() - {"messages", "context"}:
        raise SupportError(400, "会话请求应包含 messages 和可选的 context。")
    messages = payload.get("messages")
    if not isinstance(messages, list) or not messages:
        raise SupportError(400, "请先输入一条用户消息。")
    for item in messages:
        if (not isinstance(item, dict) or item.get("role") not in ("user", "assistant")
                or not isinstance(item.get("content"), str)):
            raise SupportError(400, "请检查消息角色与文本内容。")
    if messages[-1]["role"] != "user" or not 0 < len(messages[-1]["content"].strip()) <= 1200:
        raise SupportError(400, "请在最后一条用户消息中填写 1 至 1200 字的问题。")
    context = payload.get("context", {})
    if not isinstance(context, dict):
        raise SupportError(400, "会话上下文格式无效。")
    for key, value in context.items():
        if value is None:
            continue
        if key in ("product_id", "compare_product_id", "order_id", "as_of", "signed_on", "target_connector",
                   "conflict_order_id", "pending_date", "public_product_id", "knowledge_product_id",
                   "knowledge_variant", "guidance_product_id"):
            valid = isinstance(value, str)
        elif key in ("opened", "quality_verified"):
            valid = isinstance(value, bool)
        elif key in ("pending", "candidate_product_ids"):
            valid = isinstance(value, list) and all(isinstance(entry, str) for entry in value)
        else:
            continue
        if not valid:
            raise SupportError(400, "会话上下文字段类型无效，请重新选择商品或订单。")
    return messages, context


def serve(shop, bind, port, results, support_db=DEFAULT_DB, operator_key=None, commerce=None, public_shadow=None,
          candidate_plan=None, reviewed_answers=None, object_identity=True, field_choices=None,adjudicator=None,
          mixed_authority=False, page_selections=None, turn_receipts=None, page_materials=None):
    if bind != "127.0.0.1":
        raise ValueError("本地演示服务仅支持 127.0.0.1")
    web = ROOT / "web"
    identity = None
    if object_identity and commerce is not None and commerce.public_catalog is not None:
        from catalogue_scoped_objects import ScopedObjectIdentity
        identity = ScopedObjectIdentity(commerce.public_catalog)
    mixed = None
    if mixed_authority:
        from commerce_mixed_authority import MixedAuthority
        mixed = MixedAuthority(commerce, adjudicator, identity)
        commerce.mixed_authority = mixed
    tickets = commerce.handoff.tickets if commerce is not None and commerce.handoff is not None else Tickets(support_db)

    class Handler(BaseHTTPRequestHandler):
        def log_request(self, code="-", size="-"):
            method = self.command if self.command in ("GET", "POST") else "HTTP"
            self.log_message("%s %s", method, code)

        def log_error(self, format, *args):
            self.log_message("HTTP request error")

        def write_response(self, status, body, mime, cache="no-store", retry_after=None):
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            if retry_after is not None:
                self.send_header("Retry-After", str(retry_after))
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

        def send_json(self, status, value, retry_after=None):
            self.write_response(status, json.dumps(value, ensure_ascii=False).encode(), "application/json; charset=utf-8",
                                retry_after=retry_after)

        def read_json(self, limit):
            if self.headers.get_content_type() != "application/json":
                raise SupportError(415, "请求需要 application/json 格式。")
            lengths = self.headers.get_all("Content-Length", [])
            if self.headers.get("Transfer-Encoding") or len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdecimal():
                raise SupportError(400, "请求长度无效，请重新提交。")
            if len(lengths[0]) > 10 or int(lengths[0]) > limit:
                raise SupportError(413, "请求内容过长，请缩短后重试。")
            length = int(lengths[0])
            if length == 0:
                raise SupportError(400, "请提交 JSON 请求内容。")
            timeout = self.connection.gettimeout()
            self.connection.settimeout(3)
            try:
                raw = self.rfile.read(length)
            except TimeoutError:
                raise SupportError(408, "请求内容未传输完成，请重新提交。") from None
            finally:
                self.connection.settimeout(timeout)
            if len(raw) != length:
                raise SupportError(400, "请求内容不完整，请重新提交。")
            try:
                data = json.loads(raw.decode("utf-8"))
                # Reject isolated UTF-16 surrogates and nonfinite numbers before persisting or echoing.
                json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8")
                return data
            except (ValueError, RecursionError):
                raise SupportError(400, "请求不是有效的 UTF-8 JSON，请检查后重试。") from None

        def do_GET(self):
            url = urlsplit(self.path)
            if url.path.startswith(COMMERCE_PREFIX):
                self.commerce_request("GET", url)
            elif url.path == "/api/support/tickets":
                self.support_request("list")
            elif url.path in ("/operator", "/operator.js", "/api/operator/tickets") and operator_key:
                self.support_request("operator", url)
            elif url.path == "/api/bootstrap":
                payload = {
                    "products": list(shop.products.values()), "orders": list(shop.orders.values()),
                    "policies": [{key: policy[key] for key in ("id", "version", "title", "topic", "effective_from")}
                                 for policy in shop.policies],
                    "as_of": shop.as_of, "suggestions": SUGGESTIONS,
                    "mode": "模型增强可用" if shop.rerank or shop.classify else "本地规则与检索",
                }
                self.send_json(200, payload)
            elif url.path == "/api/evidence":
                params = parse_qs(url.query)
                try:
                    source = shop.evidence(params.get("id", [""])[0], params.get("version", [""])[0],
                                           params.get("as_of", [None])[0])
                except ValueError:
                    self.send_json(400, {"error": "无效的咨询参考日"})
                    return
                if source is None and commerce is not None:
                    source = commerce.evidence(params.get("id", [""])[0], params.get("version", [""])[0])
                self.send_json(200, source) if source else self.send_json(404, {"error": "未找到此版本的资料"})
            elif url.path == "/api/results":
                reports = []
                if results.is_dir():
                    for file in sorted(results.glob("*.json")):
                        try:
                            report = json.loads(file.read_text(encoding="utf-8"))
                            if all(key in report for key in ("label", "cases", "passed", "metrics")):
                                reports.append(report)
                        except (OSError, ValueError, TypeError):
                            continue
                self.send_json(200, {"reports": reports})
            elif url.path == "/api/health":
                self.send_json(200, {"status": "ready"})
            elif url.path in ("/", "/index.html", "/styles.css", "/app.js"):
                self.serve_asset(url.path.lstrip("/") or "index.html")
            else:
                self.send_json(404, {"error": "未找到页面"})

        def serve_asset(self, name):
            path = web / name
            if not path.is_file():
                self.send_json(404, {"error": "页面资源尚未准备"})
                return
            mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
            self.write_response(200, path.read_bytes(), mime + "; charset=utf-8")

        def operator_request(self, url):
            if url.path in ("/operator", "/operator.js"):
                if url.query:
                    raise SupportError(400, "请直接打开本机值班页面。")
                self.serve_asset("operator.html" if url.path == "/operator" else "operator.js")
                return
            self.require_operator()
            if url.path == "/api/operator/resolve":
                if url.query:
                    raise SupportError(400, "请在请求正文中提交处理说明。")
                data = self.read_json(16384)
                if not isinstance(data, dict) or data.keys() != {"id", "message"}:
                    raise SupportError(400, "请提供完整工单编号和处理说明。")
                ticket = tickets.resolve(ticket_number(data["id"]), data["message"])
                self.send_json(200, {"ticket": ticket})
                return
            filters = parse_qs(url.query, keep_blank_values=True)
            states = filters.get("status", ["queued"])
            if (filters.keys() - {"status"} or len(states) != 1
                    or states[0] not in ("queued", "cancelled", "resolved")):
                raise SupportError(400, "请选择一个有效的工单状态。")
            rows = tickets.queued() if states[0] == "queued" else tickets.history(states[0])
            self.send_json(200, {"tickets": rows})

        def require_operator(self):
            if operator_key is None:
                raise CommerceError(404, "not_found", "未启用值班业务接口。")
            supplied = self.headers.get_all("X-ShopFAQ-Operator", [])
            if len(supplied) != 1 or not hmac.compare_digest(supplied[0].encode(), operator_key):
                raise CommerceError(403, "forbidden", "值班密钥无效，请在本机值班页面重新输入。")

        def require_local_origin(self):
            port = self.server.server_port
            allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
            if port == 80:
                allowed_hosts.update(("127.0.0.1", "localhost"))
            hosts = self.headers.get_all("Host", [])
            origins = self.headers.get_all("Origin", [])
            if len(hosts) != 1 or hosts[0].lower() not in allowed_hosts:
                raise CommerceError(403, "origin_rejected", "请通过本机演示服务访问。")
            if origins and (len(origins) != 1 or origins[0].lower() != "http://" + hosts[0].lower()):
                raise CommerceError(403, "origin_rejected", "请在同一站点重试。")

        def anonymous_shadow(self):
            if public_shadow is None and candidate_plan is None and reviewed_answers is None and identity is None and field_choices is None:
                return False
            for header in self.headers.keys():
                name = header.casefold()
                if (name in {"authorization", "proxy-authorization", "cookie", "cookie2", "x-api-key"}
                        or name.startswith("x-shopfaq-") or any(secret in name for secret in
                            ("token", "credential", "authorization", "signature", "password", "session-key", "access-key"))):
                    return False
            return True

        def observe_public(self, route, payload):
            if page_materials:
                from catalogue_material_navigation import marked
                ms=payload.get("messages",payload.get("history",[]))
                if marked(payload.get("question","")) or any(marked(m["content"]) for m in ms):return
            try:
                self.require_local_origin()
            except Exception:
                return
            if mixed and not mixed.observable(route, payload):
                return
            for observer in (candidate_plan, public_shadow):
                if observer is not None:
                    try:
                        observer.observe(route, payload)
                    except Exception:
                        # The authoritative response is already complete.
                        pass

        def reviewed_public(self, route, payload, original, *, verified_page_sku=None, turn_receipt=None):
            resolved=self._reviewed_public(route,payload,original,verified_page_sku=verified_page_sku,turn_receipt=turn_receipt)
            if adjudicator is not None and self.anonymous_shadow() and getattr(adjudicator,"final_scope",None):
                resolved=adjudicator.final_scope.apply(adjudicator,commerce,route,payload,resolved)
            if adjudicator is None or not self.anonymous_shadow() or mixed and not mixed.observable(route,payload):
                return resolved
            # Interactive choices/continuations can return before the normal
            # per-field pipeline. Issuing an earlier handle cannot grant a
            # later request for a different manufacturer document or market.
            from catalogue_document_integrity import final_document_check
            return final_document_check(adjudicator,commerce,route,payload,resolved)

        def _reviewed_public(self, route, payload, original, *, verified_page_sku=None, turn_receipt=None):
            if (reviewed_answers is None and identity is None and field_choices is None) or not self.anonymous_shadow():
                return original
            try:
                self.require_local_origin()
            except Exception:
                return original
            submitted=None
            try:
                if page_materials:
                    clicked=page_materials.clicked(commerce,route,payload,verified_page_sku)
                    if clicked is not None:return clicked
                if mixed:
                    reviewed=mixed.retired_request(route,payload)
                    if reviewed is not None:
                        submitted=payload
                        payload,original=reviewed
                    composition = mixed.public_request(route, payload, verified_page_sku=verified_page_sku)
                    if composition is not None:
                        return composition
                resolved = identity.answer(commerce,route,payload,original) if identity is not None else None
                if resolved is None:
                    resolved = reviewed_answers.reviewed_answer(commerce,route,payload,original) if reviewed_answers else original
                if adjudicator is not None:
                    # Establish final SKU ownership before auditing a source's
                    # narrower conditions. A later legacy lookup must not
                    # reinsert an answer rejected for its assembly scope.
                    resolved=identity.final_owner_answer(commerce,route,payload,resolved)
                    try:
                        resolved=adjudicator.answer(commerce,route,payload,resolved,prior=original)
                        compiled=getattr(adjudicator,"compiled_fields",None)
                        if compiled is not None:
                            resolved=compiled.answer(commerce,route,payload,resolved,verified_page_sku)
                    except Exception:
                        pass
                if field_choices is not None:
                    try:
                        resolved = field_choices.offer(commerce,route,payload,resolved)
                    except Exception:
                        pass
            except Exception:
                resolved = original
            if adjudicator is not None:
                from catalogue_withdrawal import final_withdrawal
                resolved=final_withdrawal(commerce,route,payload,resolved,coverage=adjudicator.coverage,typed=bool(adjudicator.typed))
                if (page_materials and verified_page_sku and submitted is None
                        and (mixed is None or mixed.observable(route,payload))):
                    try:
                        resolved=page_materials.options_for_page(route,payload,resolved,verified_page_sku)
                    except Exception:
                        pass
                if turn_receipts and submitted is None and verified_page_sku is None and (mixed is None or mixed.observable(route,payload)):
                    try:
                        resolved=turn_receipts.apply(route,payload,resolved,turn_receipt)
                    except (KeyError,TypeError,ValueError):
                        pass
                return mixed.restore_plan(route,submitted,resolved) if submitted is not None else resolved
            return identity.final_owner_answer(commerce,route,payload,resolved) if identity is not None else resolved

        def public_page_payload(self, payload, web):
            if not isinstance(payload, dict) or "page_selection" not in payload:
                return payload, None
            self.require_local_origin()
            if page_selections is None:
                raise CommerceError(409, "public_page_selection_unavailable",
                                    "尚未配置可验证的商品页上下文。")
            checked = page_selections.apply(payload, web)
            sku = checked["context"]["public_product_id"] if web else checked["product_id"]
            return checked, sku

        def issue_public_page(self):
            try:
                self.require_local_origin()
                if page_selections is None:
                    raise CommerceError(404, "not_found", "尚未配置可验证的商品页上下文。")
                self.send_json(200, page_selections.issue(self.read_json(1024)))
            except CommerceError as exc:
                self.send_json(exc.status, {"code": exc.code, "error": str(exc)})
            except SupportError as exc:
                self.send_json(exc.status, {"code": "invalid_request", "error": str(exc)})

        def commerce_request(self, method, url):
            if commerce is None:
                self.send_json(404, {"code": "not_found", "error": "尚未启用独立业务接口。"})
                return
            try:
                self.require_local_origin()
                headers = self.headers.get_all("Authorization", [])
                auth = headers[0] if len(headers) == 1 else None
                observe = (method == "POST" and self.path == "/api/commerce/knowledge" and self.anonymous_shadow())
                payload = None
                verified_page_sku = None
                turn_receipt = None
                body_read_started = False

                def read_body():
                    nonlocal payload, body_read_started, verified_page_sku, turn_receipt
                    body_read_started = True
                    body = self.read_json(16384)
                    if method == "POST" and url.path == "/api/commerce/knowledge":
                        if turn_receipts and isinstance(body,dict):
                            turn_receipt=body.pop("public_turn_receipt",None)
                        body, verified_page_sku = self.public_page_payload(body, web=False)
                    if observe:
                        payload = body
                    return body

                status, result = commerce.dispatch(
                    method, url, lambda: commerce.access.authenticate(auth),
                    self.require_operator, read_body, auth,
                )
                if observe and status == 200 and payload is not None:
                    result = self.reviewed_public(url.path, payload, result, verified_page_sku=verified_page_sku,turn_receipt=turn_receipt)
                self.send_json(status, result)
                if observe and status == 200 and payload is not None:
                    self.observe_public(url.path, payload)
            except CommerceError as exc:
                if (exc.status == 401 and method == "POST" and url.path == "/api/commerce/chat"
                        and not body_read_started):
                    self.discard_rejected_chat_body()
                temporary = exc.status == 503 and exc.code.endswith("_busy")
                result = {"code": exc.code, "error": str(exc)}
                if temporary:
                    result["retryable"] = True
                self.send_json(exc.status, result, retry_after=2 if temporary else None)
            except SupportError as exc:
                self.send_json(exc.status, {"code": "invalid_request", "error": str(exc)})
            except sqlite3.OperationalError:
                self.send_json(503, {"code": "storage_unavailable", "error": "业务数据库暂不可用，请按原请求重试。",
                                     "retryable": True}, retry_after=2)
            except sqlite3.DatabaseError:
                self.send_json(503, {"code": "storage_error", "error": "业务数据读取失败，请联系本机值班人员。",
                                     "retryable": False})

        def discard_rejected_chat_body(self):
            """Boundedly discard only a small, unambiguous unparsed body after 401."""
            lengths = self.headers.get_all("Content-Length", [])
            encodings = self.headers.get_all("Content-Encoding", [])
            transfer = self.headers.get_all("Transfer-Encoding", [])
            if (len(lengths) != 1 or transfer or len(encodings) > 1 or
                    encodings and encodings[0].strip().lower() not in ("", "identity") or
                    not lengths[0].isascii() or not lengths[0].isdecimal() or len(lengths[0]) > 5):
                self.close_connection = True
                return
            length = int(lengths[0])
            if not 1 <= length <= 16384:
                self.close_connection = True
                return
            deadline = time.monotonic() + 0.25
            old_timeout = self.connection.gettimeout()
            received = 0
            try:
                while received < length:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        break
                    self.connection.settimeout(remaining)
                    chunk = self.rfile.read1(min(4096, length - received))
                    if not chunk:
                        break
                    received += len(chunk)
            except (TimeoutError, OSError):
                pass
            finally:
                self.connection.settimeout(old_timeout)
            if received != length:
                self.close_connection = True

        def support_request(self, operation, url=None):
            try:
                self.require_local_origin()
                if operation == "operator":
                    self.operator_request(url)
                    return
                visitors = self.headers.get_all("X-ShopFAQ-Visitor", [])
                visitor = visitor_hash(visitors[0] if len(visitors) == 1 else None)
                if operation == "list":
                    self.send_json(200, {"tickets": tickets.list(visitor)})
                    return
                data = self.read_json(16384)
                if operation == "cancel":
                    if not isinstance(data, dict) or data.keys() != {"id"}:
                        raise SupportError(400, "请提供有效的工单编号。")
                    self.send_json(200, {"ticket": tickets.cancel(visitor, ticket_number(data["id"]))})
                else:
                    ticket, created = tickets.create(visitor, *parse_create(data, shop))
                    self.send_json(201 if created else 200, {"ticket": ticket})
            except SupportError as exc:
                self.send_json(exc.status, {"error": str(exc)})
            except (ValueError, RecursionError):
                self.send_json(400, {"error": "工单请求格式无效。"})
            except sqlite3.OperationalError:
                self.send_json(503, {"error": "工单存储暂不可用，请稍后使用原请求重试。",
                                     "retryable": True}, retry_after=2)
            except sqlite3.DatabaseError:
                self.send_json(503, {"error": "工单库读取失败，请联系本机演示值班人。", "retryable": False})

        def do_POST(self):
            url = urlsplit(self.path)
            if self.path == "/api/public-page-selection":
                self.issue_public_page()
                return
            if url.path.startswith(COMMERCE_PREFIX):
                self.commerce_request("POST", url)
                return
            if url.path == "/api/operator/resolve" and operator_key:
                self.support_request("operator", url)
                return
            if self.path == "/api/support/tickets":
                self.support_request("create")
                return
            if self.path == "/api/support/cancel":
                self.support_request("cancel")
                return
            if self.path != "/api/chat":
                self.send_json(404, {"error": "未找到接口"})
                return
            try:
                body=self.read_json(65536)
                turn_receipt=body.pop("public_turn_receipt",None) if turn_receipts and isinstance(body,dict) else None
                body, verified_page_sku = self.public_page_payload(body, web=True)
                messages, context = chat_inputs(body)
                reply = commerce.public_chat(messages[-1]["content"], context, messages[:-1]) if commerce else None
                if reply is None:
                    reply = shop.resolve(messages, context, require_current_policy=commerce is not None)
            except CommerceError as exc:
                self.send_json(exc.status, {"code": exc.code, "error": str(exc)})
                return
            except SupportError as exc:
                self.send_json(exc.status, {"error": str(exc)})
                return
            except (ValueError, TypeError, KeyError):
                self.send_json(400, {"error": "请检查问题和会话内容"})
                return
            reply = self.reviewed_public("/api/chat", {"messages": messages, "context": context}, reply,
                                         verified_page_sku=verified_page_sku,turn_receipt=turn_receipt)
            self.send_json(200, reply)
            if self.anonymous_shadow():
                self.observe_public("/api/chat", {"messages": messages, "context": context})

    with ThreadingHTTPServer((bind, port), Handler) as server:
        print(f"Local portal http://{bind}:{server.server_port}", flush=True)
        server.serve_forever()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", default=8761, type=int)
    parser.add_argument("--results", default=ROOT / "results", type=Path)
    parser.add_argument("--support-db", default=DEFAULT_DB, type=Path)
    parser.add_argument("--operator-ui", action="store_true", help="启用本机值班页面，需要 SHOPFAQ_OPERATOR_KEY")
    parser.add_argument("--commerce-api", action="store_true", help="启用隔离的顾客、订单及售后接口")
    parser.add_argument("--no-object-identity", action="store_true", help="关闭匿名公开规格的逐对象型号解析")
    parser.add_argument("--public-page-selection-ttl", type=int, default=300, choices=range(1, 901),
                        metavar="1-900", help="公开商品页上下文有效期（秒）")
    parser.add_argument("--catalogue-profile", type=Path, help="从安装清单校验并启用原厂资料目录")
    parser.add_argument("--spec-field-contracts", type=Path, action="append", default=[],
                        help="启用绑定原始资料的公开字段合约，可以重复指定")
    parser.add_argument("--spec-source-inventory", type=Path, action="append", default=[],
                        help="本机原件清单及相对归档位置，可以重复指定")
    parser.add_argument("--public-field-choices",action="store_true",help="为未能独证的公开子问提供限时原厂资料选项")
    parser.add_argument("--public-adjudication",action="store_true",help="在匿名逐问中核对原厂属性、部件和出处")
    parser.add_argument("--public-scope-certificates",action="store_true",help="在匿名原厂核验中记录逐问原文依据")
    parser.add_argument("--reviewed-request-ceiling",type=Path,help="离线核对已审原话语义与档案，按完整买家话轮精确匹配")
    parser.add_argument("--learned-public-request",type=Path,help="本地实验：从原问生成语义并核对公开原件")
    parser.add_argument("--public-archive-scope",type=Path,help="对已审原厂行的最终引用核验当前实物和量的归属")
    parser.add_argument("--native-request-study",choices=("archive-only","reviewed-ceiling","frozen-base","learned","source-options"),
                        help="仅本地训练资料，使用独立原件条件核对完整请求")
    parser.add_argument("--reviewed-family-variants",type=Path,help="只根据已审系列和独立型号款式恢复公开商品标识")
    parser.add_argument("--compiled-manufacturer-fields",action="store_true",help="启用已回读原件及其受审字段问法")
    parser.add_argument("--public-turn-receipts",action="store_true",help="为已经逐问核实的匿名原厂答复签发短时续问凭据")
    parser.add_argument("--public-page-materials",type=Path,help="在验签商品页使用本机冻结排序模型提供可选的厂商资料")
    parser.add_argument("--public-question-coverage",action="store_true",help="用买家原句位置逐项核实公开属性")
    parser.add_argument("--public-typed-evidence",action="store_true",help="逐问核对归档的配件、件数、编号和兼容方向")
    parser.add_argument("--public-source-claims",action="store_true",help="用归档中可精确定位的原始条目核实公开规格")
    parser.add_argument("--public-question-frames", action="store_true", help="按原问的部件、关系和方向核对已归档的资料")
    parser.add_argument("--public-pdf-specs", action="store_true", help="逐问核实原厂 PDF 规格表单元格与条件量表")
    parser.add_argument("--public-source-relations", action="store_true", help="逐问核实资料中的兼容方向、条件与明确排除项")
    parser.add_argument("--public-mixed-authority", action="store_true", help="逐问分开核实公开资料与只读订单")
    parser.add_argument("--public-nomination-replay",help="与当前公开目录版本绑定的本地逐问提名")
    parser.add_argument("--public-choice-ttl",type=int,default=300)
    parser.add_argument("--public-choice-bge-dir",type=Path,help="可选的本机只读 CPU BGE 提名模型目录")
    parser.add_argument("--semantic-model", type=Path, help="显式启用已审核的本地字段模型")
    parser.add_argument("--scope-shadow-model", type=Path, help="用本地模型评估公开规格证据适用性，记录影子结果")
    parser.add_argument("--public-scope-shadow-url", help="匿名公开规格影子诊断的本机回环 /v1 地址")
    parser.add_argument("--public-scope-shadow-model", help="匿名公开规格影子诊断的本地模型名")
    parser.add_argument("--public-scope-shadow-log", type=Path, help="只包含摘要、跨度和公开卡指针的 JSONL 文件")
    parser.add_argument("--public-candidate-plan-log", type=Path, help="匿名逐问候选观测 JSONL，只保存摘要、原文位置与公开证据指针")
    parser.add_argument("--reviewed-public-plan-answers", action="store_true", help="启用匿名公开逐问的目录核证答复")
    parser.add_argument("--spec-catalog", action="append", type=Path, default=[],
                        help="追加本地、有可回读来源的规格事实 JSONL；可重复指定")
    parser.add_argument("--spec-source-manifest", action="append", type=Path, default=[],
                        help="追加绑定目录文件摘要与文档记录的审核清单；可重复指定")
    parser.add_argument("--commerce-db", default=ROOT / "local-run" / "commerce.sqlite3", type=Path)
    parser.add_argument("--commerce-access-db", default=ROOT / "local-run" / "commerce-access.sqlite3", type=Path)
    parser.add_argument("--reranker")
    parser.add_argument("--embedding")
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    parser.add_argument("--llm-url")
    parser.add_argument("--llm-model", default="Qwen/Qwen3.8-27B")
    args = parser.parse_args()
    if args.catalogue_profile:
        from catalogue_release import apply_catalogue_profile
        try:apply_catalogue_profile(args)
        except (ValueError,OSError) as exc:parser.error(str(exc))
    shadow_options = (args.public_scope_shadow_url, args.public_scope_shadow_model, args.public_scope_shadow_log)
    if args.reviewed_public_plan_answers and not args.commerce_api:
        parser.error("逐问公开答复需要 --commerce-api")
    if args.public_candidate_plan_log and (not args.commerce_api or args.public_scope_shadow_log and
            args.public_scope_shadow_log.resolve() == args.public_candidate_plan_log.resolve()):
        parser.error("逐问候选观测需要 --commerce-api 及单独的日志文件")
    if any(shadow_options) and not (all(shadow_options) and args.commerce_api):
        parser.error("公开规格影子诊断需要 --commerce-api 及全部三项 --public-scope-shadow 参数")
    operator_key = None
    if args.operator_ui:
        value = os.environ.get("SHOPFAQ_OPERATOR_KEY", "")
        if not 32 <= len(value) <= 512 or not all(33 <= ord(ch) <= 126 for ch in value):
            parser.error("请设置 SHOPFAQ_OPERATOR_KEY，为 32 至 512 个可见 ASCII 字符的随机密钥。")
        operator_key = value.encode()
    rerank = LocalScores(args.reranker, args.device) if args.reranker else None
    dense = LocalScores(args.embedding, args.device, embedding=True) if args.embedding else None
    router = LocalRouter(args.llm_url, args.llm_model) if args.llm_url else None
    shop = Shop(rerank=rerank, dense=dense, classify=router)
    commerce = None
    if args.commerce_api:
        from after_sales import AfterSales
        from commerce_access import CustomerAccess
        from commerce_catalog import CommerceCatalog
        from commerce_handoff import CommerceHandoff
        from commerce_inventory import Inventory
        from commerce_knowledge import Knowledge
        from public_catalog import BRAND_CATALOGUE, PublicCatalog, SNAPSHOT
        from product_guidance import ProductGuidance

        databases = {path.resolve() for path in (args.support_db, args.commerce_db, args.commerce_access_db)}
        if len(databases) != 3:
            parser.error("工单、业务和会话数据库需要使用各自独立的路径。")
        catalog = CommerceCatalog(shop)
        guidance = ProductGuidance()
        field_model = None
        if args.semantic_model:
            from semantic_evidence import SemanticEvidence

            field_model = SemanticEvidence.load(args.semantic_model)
        scope_model = None
        if args.scope_shadow_model:
            from catalogue_scope_model import CatalogueScopeModel

            scope_model = CatalogueScopeModel.load(args.scope_shadow_model)
        commerce = CommerceAPI(catalog, AfterSales(args.commerce_db, catalog),
                               CustomerAccess(args.commerce_access_db, catalog.customer_ids), guidance,
                               CommerceHandoff(Tickets(args.support_db), catalog),
                               inventory=Inventory(catalog, guidance), knowledge=Knowledge(model=field_model),
                               public_catalog=PublicCatalog(model=field_model, extra_paths=args.spec_catalog,
                                                            record_manifests=args.spec_source_manifest, scope_model=scope_model,
                                                            field_contracts=args.spec_field_contracts,
                                                            source_inventories=args.spec_source_inventory)
                               if SNAPSHOT.is_file() or BRAND_CATALOGUE.is_file() or args.spec_catalog else None)
    public_shadow = None
    if all(shadow_options):
        from public_scope_shadow import PublicScopeShadow
        if commerce.public_catalog is None:
            parser.error("公开规格影子诊断需要已加载的公开商品资料")
        try:
            public_shadow = PublicScopeShadow(commerce.public_catalog, *shadow_options)
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
    candidate_plan = None
    if args.public_candidate_plan_log:
        from catalogue_candidate_plan import PublicCandidatePlan
        if commerce.public_catalog is None:
            parser.error("逐问候选观测需要已加载的公开目录")
        try:
            candidate_plan = PublicCandidatePlan(commerce.public_catalog, args.public_candidate_plan_log)
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
    reviewed_answers = None
    if args.reviewed_public_plan_answers:
        from catalogue_candidate_plan import PublicCandidatePlan
        if commerce.public_catalog is None:
            parser.error("逐问公开答复需要已加载的公开目录")
        reviewed_answers = candidate_plan or PublicCandidatePlan(commerce.public_catalog)
    field_choices=None
    ranker=None
    if args.public_choice_bge_dir and (args.public_field_choices or args.public_adjudication):
        from catalogue_choices import LocalChoiceRanker
        ranker=LocalChoiceRanker(args.public_choice_bge_dir)
    if args.public_field_choices:
        if commerce is None or commerce.public_catalog is None or not args.spec_field_contracts:
            parser.error("公开字段确认需要启用本地业务接口、公开目录和资料合约")
        from catalogue_choices import LocalChoiceRanker, PublicFieldChoices
        field_choices=PublicFieldChoices(commerce.public_catalog,args.public_choice_ttl,ranker)
    adjudicator=None
    if args.public_question_coverage and not args.public_adjudication:parser.error("逐问位置需要启用公开原件核实")
    if args.public_typed_evidence and not args.public_question_coverage:parser.error("类型证据需要启用逐问位置")
    if args.public_source_claims and not args.public_typed_evidence:parser.error("来源断言需要启用类型证据")
    if args.public_question_frames and not args.public_source_claims:
        parser.error("原问关系核验需要启用来源断言")
    if args.public_pdf_specs and not args.public_source_claims:
        parser.error("PDF 规格表核验需要启用来源断言")
    if args.public_source_relations and not args.public_source_claims:
        parser.error("兼容关系核验需要启用来源断言")
    if args.public_mixed_authority and not args.public_question_coverage:
        parser.error("公开与订单混问需要启用逐问位置")
    if args.public_nomination_replay and not args.public_adjudication:
        parser.error("本地逐问提名需要启用公开原件核对")
    if args.public_scope_certificates and not (args.public_adjudication and args.public_question_coverage):
        parser.error("原文作用域核验需要公开逐问证据与原始位置")
    if args.public_turn_receipts and not args.public_scope_certificates:
        parser.error("公开逐问续接需要完整原文核验")
    if args.learned_public_request and args.reviewed_request_ceiling:
        parser.error("自动请求模型与预存人工上限不可一起使用")
    if args.public_archive_scope and not args.public_adjudication:
        parser.error("适用性核验需要已启用的公开原件")
    if args.native_request_study and not args.public_scope_certificates:
        parser.error("原生请求实验须启用正式匿名目录和原问位置")
    if args.reviewed_family_variants and not args.public_adjudication:
        parser.error("系列款式身份核验需要正式原件目录")
    if args.compiled_manufacturer_fields and not args.public_adjudication:
        parser.error("原件字段核验需要匿名公开目录")
    if (args.reviewed_request_ceiling or args.learned_public_request) and not args.public_scope_certificates:
        parser.error("离线语义上限对照需要逐问原件与来源核实")
    if args.public_adjudication:
        if commerce is None or commerce.public_catalog is None or not args.spec_field_contracts or args.no_object_identity:
            parser.error("逐问证据核验需要匿名对象解析和原件字段合约")
        from catalogue_adjudication import PublicAdjudicator
        from catalogue_nominations import NominationReplay
        replay=NominationReplay(args.public_nomination_replay,commerce.public_catalog) if args.public_nomination_replay else None
        adjudicator=PublicAdjudicator(commerce.public_catalog,ranker,replay,args.public_question_coverage,args.public_typed_evidence,
                                     args.public_source_claims,question_frames=args.public_question_frames,pdf_specs=args.public_pdf_specs,
                                     source_relations=args.public_source_relations,scope_certificates=args.public_scope_certificates)
        if args.reviewed_request_ceiling:
            from catalogue_reviewed_request import ReviewedRequest
            adjudicator.reviewed_request = ReviewedRequest(adjudicator,args.reviewed_request_ceiling)
        if args.compiled_manufacturer_fields:
            from catalogue_compiled_fields import CompiledFields
            adjudicator.compiled_fields=CompiledFields(adjudicator)
        if args.learned_public_request:
            from catalogue_request_model import LearnedRequest
            adjudicator.reviewed_request=LearnedRequest(adjudicator,args.learned_public_request)
        if args.public_archive_scope:
            from catalogue_final_scope import FinalPublicScope
            adjudicator.final_scope=FinalPublicScope(adjudicator,args.public_archive_scope)
        if args.native_request_study:
            from catalogue_native_request import NativeArchiveRequest
            adjudicator.native_study=NativeArchiveRequest(adjudicator,args.native_request_study)
        if args.reviewed_family_variants:
            from catalogue_family_binding import FamilyBindings
            adjudicator.family_bindings=FamilyBindings(adjudicator.catalogue,args.reviewed_family_variants)
    page_selections = None
    if args.catalogue_profile and commerce is not None and commerce.public_catalog is not None:
        from public_page_selection import PublicPageSelections
        page_selections = PublicPageSelections(commerce.public_catalog, args.catalogue_profile.resolve(),
                                               args.spec_catalog, ttl=args.public_page_selection_ttl)
    turn_receipts=None
    if args.public_turn_receipts:
        from public_turn_receipt import PublicTurnReceipts
        turn_receipts=PublicTurnReceipts(adjudicator,ttl=args.public_page_selection_ttl)
    page_materials=None
    if args.public_page_materials:
        if not page_selections or not adjudicator:
            parser.error("商品页资料导航需要已校验的公开目录及原厂资料核验")
        from catalogue_choices import LocalChoiceRanker
        from catalogue_material_navigation import PageMaterials
        page_materials=PageMaterials(adjudicator,LocalChoiceRanker(args.public_page_materials),args.public_choice_ttl)
    serve(shop, "127.0.0.1", args.port, args.results, args.support_db, operator_key, commerce, public_shadow, candidate_plan,
          reviewed_answers, object_identity=not args.no_object_identity, field_choices=field_choices,adjudicator=adjudicator,
          mixed_authority=args.public_mixed_authority, page_selections=page_selections,turn_receipts=turn_receipts,page_materials=page_materials)


if __name__ == "__main__":
    main()
