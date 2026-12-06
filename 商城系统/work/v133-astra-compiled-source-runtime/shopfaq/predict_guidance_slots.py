"""Create blind model predictions for the multi-category guidance challenge."""

import argparse
import json
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from product_guidance import ProductGuidance


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, newurl):
        return None


def evidence_catalog(guide):
    catalog, valid_refs = [], {}
    for product in guide.products.values():
        key = product["id"]
        topics = ["spec", "use", "packing", "fit", *(item["topic"] for item in product.get("details", []))]
        sources = [source for topic in topics if (source := guide.evidence(f"{key}/{topic}", guide.version))]
        docs = {source["id"]: source["body"] for source in sources}
        if "fit" in product:
            fit = product["fit"]
            docs[f"{key}/fit"] = {field: fit[field] for field in ("slot", "label", "unit", "rows")}
        catalog.append({"product_id": key, "name": product["name"], "category": product["category"],
                        "aliases": product["aliases"], "docs": docs})
        valid_refs.update((source["id"], {k: source[k] for k in ("id", "title", "version", "text")})
                          for source in sources)
    return catalog, valid_refs


def blind_inputs(path):
    rows = []
    seen = set()
    with path.open(encoding="utf-8-sig") as lines:
        for line in lines:
            if not line.strip():
                continue
            row = json.loads(line)
            if (not isinstance(row, dict) or not {"id", "question"} <= row.keys()
                    or row.keys() - {"id", "question", "product_id"} or not isinstance(row["id"], str)
                    or row["id"] in seen or not isinstance(row["question"], str) or not 1 <= len(row["question"]) <= 1200):
                raise ValueError("Only question-only JSONL from verify_guidance.py --export-inputs is accepted.")
            rows.append(row)
            seen.add(row["id"])
    if not rows:
        raise ValueError("No blind inputs supplied.")
    return rows


def validate(reply, product_ids, valid_refs, nested=False):
    if not isinstance(reply, dict) or not {"action", "text", "topic", "product_id", "slots", "missing", "evidence"} <= reply.keys():
        raise ValueError("Invalid prediction fields")
    if reply["action"] not in ("answer", "clarify", "uncovered") or not isinstance(reply["text"], str):
        raise ValueError("Invalid prediction action")
    if reply["product_id"] is not None and reply["product_id"] not in product_ids:
        raise ValueError("Unknown product ID")
    if not isinstance(reply["slots"], dict) or not isinstance(reply["missing"], list) or not all(
        isinstance(field, str) for field in reply["missing"]
    ):
        raise ValueError("Invalid slot values")
    if not isinstance(reply["evidence"], list) or any(
        not isinstance(ref, dict) or ref.get("id") not in valid_refs for ref in reply["evidence"]
    ):
        raise ValueError("Unknown evidence ID")
    if any(ref["id"].split("/", 1)[0] != reply["product_id"] for ref in reply["evidence"]):
        raise ValueError("Evidence bound to a different product")
    if reply["action"] == "answer" and not reply["evidence"]:
        raise ValueError("An answer requires evidence")
    reply = {**reply, "evidence": [valid_refs[ref["id"]] for ref in reply["evidence"]]}
    if "parts" in reply:
        parts = reply["parts"]
        if nested or not isinstance(parts, list) or not 1 <= len(parts) <= 16:
            raise ValueError("Invalid response parts")
        reply["parts"] = [validate(part, product_ids, valid_refs, nested=True) for part in parts]
    return reply


def predict(rows, guide, endpoint, model, timeout):
    parsed = urlsplit(endpoint)
    if (parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "::1", "localhost"}
            or parsed.query or parsed.fragment or parsed.username is not None or parsed.password is not None):
        raise ValueError("Use a local loopback chat completions endpoint.")
    catalog, refs = evidence_catalog(guide)
    system = (
        "这是本地模拟商城顾客问答。仅使用后附商品资料。识别每个分问的商品与需求。"
        "用資料列出的槽位名和值单位；型号、数量、用途、单位冲突或关键条件缺失时先问清。"
        "资料未覆盖时仅说明局限与下一步。不可推断价格、到款、处理结果或修改订单。"
        "只返回一个 JSON 对象，必含 action(answer/clarify/uncovered)、text、topic、product_id"
        "(未确认时为null)、slots(对象)、missing(字段名数组)、evidence(对象数组，元素含id)。"
        "复合问题可加 parts，各元素使用同样字段。回答需引用对应商品的资料 ID。"
        "下面是完整的演示资料：" + json.dumps(catalog, ensure_ascii=False, separators=(",", ":"))
    )
    opener = build_opener(ProxyHandler({}), NoRedirect())
    for row in rows:
        product_id = row.get("product_id")
        if product_id is not None and (not isinstance(product_id, str) or product_id not in guide.products):
            raise ValueError("The selected product in the blind input does not exist.")
        prompt = row["question"]
        if product_id:
            prompt = f"用户当前选择的商品编号为 {product_id}。顾客原话如下：\n{prompt}"
        body = {"model": model, "temperature": 0, "max_tokens": 500,
                "chat_template_kwargs": {"enable_thinking": False},
                "messages": [{"role": "system", "content": system},
                             {"role": "user", "content": prompt}]}
        req = Request(endpoint, data=json.dumps(body, ensure_ascii=False).encode(),
                      headers={"Content-Type": "application/json"})
        try:
            with opener.open(req, timeout=timeout) as response:
                raw = json.loads(response.read(131072))
            content = raw["choices"][0]["message"]["content"].strip()
            if content.startswith("```") and content.endswith("```"):
                content = content.split("\n", 1)[1][:-3].strip()
            decoded = validate(json.loads(content), guide.products, refs)
            json.dumps(decoded, ensure_ascii=False, allow_nan=False).encode("utf-8")
            yield {"id": row["id"], "response": decoded}
        except (OSError, TypeError, KeyError, IndexError, AttributeError, ValueError):
            yield {"id": row["id"], "response": None, "error": "model_request_or_schema_failure"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", required=True, type=Path)
    parser.add_argument("--endpoint", default="http://127.0.0.1:8000/v1/chat/completions")
    parser.add_argument("--model", default="Qwen/Qwen3.8-27B")
    parser.add_argument("--timeout", type=float, default=60)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if not 0 < args.timeout <= 180:
        parser.error("timeout must be in (0, 180] seconds")
    rows = blind_inputs(args.inputs)
    with args.output.open("x", encoding="utf-8") as out:
        for result in predict(rows, ProductGuidance(), args.endpoint, args.model, args.timeout):
            out.write(json.dumps(result, ensure_ascii=False, allow_nan=False) + "\n")
    print(f"{len(rows)} question-only predictions written for independent scoring")


if __name__ == "__main__":
    main()
