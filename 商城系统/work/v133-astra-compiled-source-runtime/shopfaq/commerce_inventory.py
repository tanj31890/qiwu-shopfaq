"""Read-only stock answers from validated simulated listing snapshots."""

from datetime import date
import json
from pathlib import Path
import re

from commerce_errors import CommerceError
from engine_dates import WHEN, number as date_number
from product_guidance import EDITION, norm


DATA = Path(__file__).resolve().parent / "data" / "demo-inventory-variants.json"
STOCK = re.compile(r"现货|库存|缺货|没货|有货|无货|在售|停售|下架|还卖|卖完|断货|补货|能买到")
FUTURE = re.compile(r"何时|什么时候|哪天|明天|后天|下周|预计|能再|还会|以后|啥时候")
HISTORICAL = re.compile(r"昨天|前天|上周|上个月|去年|当时|之前|以前|20\d{2}[-年]")
VARIANT = re.compile(r"(?<![a-z0-9])(xxl|xl|xs|s|m|l|[0-9]{2})\s*(?:码|号)(?!位)", re.I)
FOREIGN = re.compile(r"别的(?:牌|款)|别家|另外一款|其它(?:型号|牌)|其他(?:型号|牌)|不同(?:型号|牌)")
COLORED = re.compile(r"(?:蓝|红|黑|白|绿|粉|灰|米|紫)色(?:款|版|的)?")
MODEL_CODE = re.compile(r"(?<![a-z0-9])(?:sku\d+|[a-z]{2,10}-\d{2,})(?![a-z0-9])")


class Inventory:
    def __init__(self, catalog, guidance, path=DATA):
        self.catalog, self.guidance = catalog, guidance
        data = json.loads(path.read_text(encoding="utf-8"))
        if date.fromisoformat(data["as_of"]) > date.fromisoformat(catalog.shop.as_of):
            raise ValueError("Inventory snapshot is after the shop date")
        self.as_of = data["as_of"]
        self.version = data["version"]
        self.guidance_rows = {}
        for product_id, variants in data["listings"].items():
            if product_id not in guidance.products or not variants:
                raise ValueError(f"Unknown or empty inventory listing: {product_id}")
            seen = set()
            out = []
            for variant in variants:
                fields = ("on_hand", "committed", "reserved", "unavailable")
                counts = [variant[k] for k in fields]
                key = variant["variant"]
                if (not isinstance(key, str) or not key or key in seen or type(variant["on_sale"]) is not bool
                        or any(type(n) is not int or n < 0 for n in counts) or sum(counts[1:]) > counts[0]):
                    raise ValueError(f"Invalid inventory ledger for {product_id}")
                seen.add(key)
                out.append({"variant": key, "on_sale": variant["on_sale"],
                            "available_units": counts[0] - sum(counts[1:]) if variant["on_sale"] else 0})
            self.guidance_rows[product_id] = out

    def product(self, product_id):
        if product_id in self.guidance_rows:
            return self.guidance.products[product_id]["name"], self.guidance_rows[product_id]
        try:
            row = self.catalog.get_product(product_id)
        except CommerceError as exc:
            if exc.status != 404:
                raise
            return None
        return row["name"], [{"variant": "标准", "on_sale": row["on_sale"],
                             "available_units": row["stock"] if row["on_sale"] else 0}]

    def source(self, product_id):
        listing = self.product(product_id)
        if listing is None:
            return None
        name, rows = listing
        body = "，".join(f'{row["variant"]} {"可售 " + str(row["available_units"]) + " 件" if row["on_sale"] else "暂停销售"}'
                        for row in rows)
        return {"id": "INVENTORY/" + product_id, "version": self.version, "title": f"{name}库存快照",
                "body": f"截至 {self.as_of} 的本地模拟库存。{body}。"}

    def evidence(self, key, version):
        prefix = "INVENTORY/"
        if version == self.version and key.startswith(prefix):
            return self.source(key[len(prefix):])
        return None

    def answer(self, question, context):
        if not STOCK.search(question):
            return None
        if FUTURE.search(question) and re.search(r"补货|有货|到货|再上架", question):
            return self._reply("uncovered", "当前只有库存快照，请联系值班客服确认补货安排。")
        explicit = []
        for match in WHEN.finditer(question):
            if not match["month"]:
                continue
            try:
                year = date_number(match["year"]) if match["year"] else date.fromisoformat(self.as_of).year
                explicit.append(date(year, date_number(match["month"]), date_number(match["day"])).isoformat())
            except (ValueError, OverflowError):
                explicit.append(None)
        no_dates = WHEN.sub("", question) if explicit else question
        if (context.get("as_of") not in {None, self.as_of}
                or any(item != self.as_of for item in explicit) or HISTORICAL.search(no_dates)):
            return self._reply("uncovered", "该时点没有可核对的库存快照。")
        selected_guide = context.get("guidance_product_id")
        exact_guides = [key for key in self.guidance.mentions(question)
                        if any(norm(alias) in norm(question) for alias in self._names(self.guidance.products[key]))]
        electronic = self.catalog.shop._product_mentions(question)
        choices = list(dict.fromkeys([*electronic, *exact_guides]))
        if not choices and re.search(r"这款|这把|这双|这件|那款", question):
            candidate = selected_guide or context.get("product_id")
            if isinstance(candidate, str) and self.product(candidate):
                choices = [candidate]
        if len(choices) != 1:
            return self._reply("clarify", "请确认要查库存的具体款式或商品编号。", missing=("product_id",))
        key = choices[0]
        row = self.guidance.products.get(key) or self.catalog.shop.products.get(key)
        residual = norm(question)
        names = self._names(row)
        if any(re.search(r"(?:不是|并非|别查|不要查)\s*" + re.escape(norm(name)), residual) for name in names):
            return self._reply("clarify", "请说明实际要查库存的型号。", missing=("product_id",))
        for name in sorted(names, key=len, reverse=True):
            residual = residual.replace(norm(name), " ")
        if EDITION.search(residual) or FOREIGN.search(residual) or MODEL_CODE.search(residual) or COLORED.search(residual):
            return self._reply("clarify", "请核对在册型号或颜色，这里的库存只对应已确认的款式。", missing=("product_id",))
        listing = self.product(key)
        if listing is None:
            return self._reply("uncovered", "该款暂无可核对的库存数据。")
        name, rows = listing
        variants = {match.upper() for match in VARIANT.findall(question)}
        if variants and not variants <= {item["variant"] for item in rows}:
            return self._reply("clarify", "该尺码没有对应的库存条目，请核对已登记的尺码。", missing=("variant_id",))
        matched = [item for item in rows if not variants or item["variant"] in variants]
        source = self.source(key)
        variant_text = "，".join(f'{item["variant"]} {("可售 " + str(item["available_units"]) + " 件") if item["available_units"] else ("暂无可售" if item["on_sale"] else "暂停销售")}'
                                 for item in matched)
        return self._reply("answer", f"{name}截至 {self.as_of} 的模拟库存，{variant_text}。",
                           {"inventory_product_id": key, "inventory_as_of": self.as_of, "inventory_variants": matched},
                           source=source)

    @staticmethod
    def _names(row):
        return [row["id"], row["name"], *row.get("aliases", []), *row.get("short_aliases", []), *row.get("specific_aliases", [])]

    @staticmethod
    def _reply(action, text, facts=None, missing=(), source=None):
        citation = {key: source[key] for key in ("id", "version", "title")} if source else None
        return {"topic": "inventory", "action": action, "text": text, "facts": facts or {},
                "missing": list(missing), "citations": [citation] if citation else []}
