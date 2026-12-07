"""Evidence-grounded product guidance for the simulated catalog."""

from collections import Counter
from decimal import Decimal
import json
from pathlib import Path
import re
import unicodedata

from commerce_errors import CommerceError


DATA = Path(__file__).resolve().parent / "data" / "guidance-demo.json"
UNITS = {
    "cm": {"厘米": 1, "公分": 1, "cm": 1, "毫米": ".1", "mm": ".1", "米": 100, "m": 100},
    "mm": {"毫米": 1, "mm": 1, "厘米": 10, "公分": 10, "cm": 10, "米": 1000, "m": 1000},
    "kg": {"kg": 1, "公斤": 1, "千克": 1, "斤": ".5", "克": ".001", "g": ".001"},
    "mL": {"ml": 1, "毫升": 1, "升": 1000, "公升": 1000, "l": 1000},
    "°C": {"°c": 1, "摄氏度": 1, "度": 1, "℃": 1},
    "岁": {"岁": 1, "周岁": 1, "个月": ".08333333333333333333333333333"},
}
PACKING = r"装箱|箱里|盒里|盒子里|包装里|配件|标配|随机附|配了|带了啥|附带|随箱|随盒|送不送|有没有送|送啥|都给|带不带|配不配|带啥|包里|包装清单|都有什么|附什么|给[吗么不]|含不含"
USE = r"怎么用|咋用|咋弄|如何使用|使用步骤|怎么操作|使用方法|咋操作|如何操作"
SPEC = r"规格|参数|什么材质|啥材质|是什么做的|啥做的"
UNKNOWN_SERVICE = r"上门|保修|退货|退款|优惠|保价|买一送|包邮|发票|开票|多久到|多少钱|价格|单卖|补寄|补发|重寄|补差|赔偿"
CLAUSES = re.compile(r"[？?！!；;。，,]+|另外|顺便(?:再)?(?:问(?:下|一下)?)?|再问(?:一下|下)?|还想(?:再)?问|以及|但是|还有(?=.{0,10}(?:吗|啥|什么|怎么|能不|有没|带|送|配|包装))|(?:和|然后|、|也想知道)(?=\s*(?:另外|还|它|这|能不能|会不会|怎么|咋|如何|能|包|配|送|有没|盒|装箱|我想|尺寸|材质|多久|上门|能否|适合|耐温|洗|可不可以))")
MEASURE_NAMES = r"身高|净胸围|胸围|腰围|肩宽|足长|脚长|脚宽|鞋垫长|鞋长|体重|净宽|净深|净高|床宽|床长|厚度|高度|深度|长度|直径|杖长|头围|颈围|水量|温度|年龄"
CN = "零〇一二两三四五六七八九十百千"

# Edition and lot identifiers qualify the evidence itself. A named base model
# does not establish that its chart or packing list also covers an update.
EDITION = re.compile(
    r"(?:迷你|旅行|便携|儿童|成人|青春|增强|升级|改良|纪念|联名|海外|国际|国行|旗舰|"
    r"专业|标准|基础|限定|定制|加大|加厚|轻量|加长|校园|试用|特别|经典|新版|复刻)(?:版|款|型)"
    r"|(?:新|旧|老|改)(?:版|款)|(?:第?[一二三四五六七八九十\d]+代)|(?:20\d{2}|[春夏秋冬]季?)款"
    r"|(?:[\da-z][\da-z.\-]*)(?:版|款|型)(?!号)|(?<![a-z])(?:lite|mini|plus|pro(?:\s*max)?|max|ultra|se)(?![a-z])"
    r"|[\u3400-\u9fff]{1,10}版(?!本|权)|批次|批号|[这那新旧老每两首末]批|批货"
    r"|(?:新|旧|换了?|更换)(?:的)?包装|(?:刚|新)(?:出|上架|上市)的|专供款|专属款"
    r"|(?:换了?|改了?)(?:小|大|新)?(?:内胆|规格|配方|材质)"
)
PERSON = re.compile(
    r"(?:(?:我家|我们家|我|咱家|咱)(?:的)?|家里的?)?"
    r"(?:爸爸|妈妈|哥哥|姐姐|弟弟|妹妹|父亲|母亲|儿子|女儿|丈夫|妻子|老公|老婆|媳妇|对象|爱人|"
    r"男朋友|女朋友|朋友|同事|外甥女?|侄[子女]|大宝|二宝|三宝|小宝|老[大二三]|"
    r"大的|小的|孩子|宝宝|小孩|爷爷|奶奶|姥姥|姥爷|外公|外婆|家人|邻居|室友|"
    r"老人|长辈|亲戚|别人|另外?一(?:个|位)人|狗狗?|猫咪?|爸|妈|哥|姐|弟|妹)"
    r"|[\u3400-\u9fff]?(?:大爷|大妈|大叔|阿姨|伯伯|叔叔|姑姑|舅舅|老师|先生|女士)"
    r"|[小老阿][王李赵张陈周刘孙吴郑林黄杨]|他(?!们|人|牌)|她(?!们)|我(?!们)"
)
SELF_ROLE = re.compile(r"(?:本人|自己|的?(?:净?胸围|脚长|足长|体重|年龄|重|能坐|能穿|能玩|穿|坐|合适|[0-9]))")
ASK_PERSON = re.compile(r"(?:能否|能不|能坐|能玩|能穿|能用|行吗|可以|合适|适合|选什|选哪|选几|穿哪|穿几|呢|该选|要选)")
GIVE_TO = re.compile(r"(?:送给|给|替|轮到|换成|是问|要问|想问|问的是|买给|对象是)\s*$")
PERSON_LABEL = re.compile(r"胸围|体重|足长|脚长|年龄|身高|腰围|头围")
PAST_MEASUREMENT = re.compile(r"上(?:个?月|周|星期)|前阵子|前段时间|去年|当时|以前|之前")
CURRENT_MEASUREMENT = re.compile(r"现在|目前|如今|今天|这会|刚(?:刚)?(?:量|称|测)")
UNNAMED_QUESTION = re.compile(
    r"^(?:那么?|请问|想问|至于|换成)?([\u3400-\u9fffA-Za-z]{1,10}?)(?:也|又|现在|到底|还)*"
    r"(?:能坐|能玩|能穿|穿几码|穿哪码|适合穿|坐得住|穿得下)"
)
SAME_PERSON = {"爸爸": "爸", "父亲": "爸", "妈妈": "妈", "母亲": "妈", "哥哥": "哥",
               "姐姐": "姐", "弟弟": "弟", "妹妹": "妹", "老公": "丈夫", "老婆": "妻子"}


def norm(value):
    return unicodedata.normalize("NFKC", value).lower().strip().replace("咋个", "怎么")


def number(value):
    if re.fullmatch(r"-?\d+(?:\.\d+)?", value):
        return Decimal(value)
    digits = dict(zip("零〇一二两三四五六七八九", (0, 0, 1, 2, 2, 3, 4, 5, 6, 7, 8, 9)))
    units = {"十": 10, "百": 100, "千": 1000}
    left, _, right = value.partition("点")
    if not left or any(c not in digits for c in right):
        raise ValueError("invalid number")
    if any(c in units for c in left):
        total = 0
        current = 0
        for c in left:
            if c in units:
                total += (current or 1) * units[c]
                current = 0
            else:
                current = digits[c]
        integer = total + current
    else:
        integer = int("".join(str(digits[c]) for c in left))
    return Decimal(str(integer) + ("." + "".join(str(digits[c]) for c in right) if right else ""))


def quantities(text, fit, structured=False):
    unit_map = fit.get("unit_factors") or UNITS[fit["unit"]]
    suffix = "|".join(map(re.escape, sorted(unit_map, key=len, reverse=True)))
    num = rf"(?:-?\d+(?:\.\d+)?|[{CN}]+(?:点[{CN}]+)?)"
    if fit["unit"] in ("mm", "cm"):
        text = re.sub(rf"({num})米({num})(?:厘米|公分)",
                      lambda m: str(number(m[1])*100 + number(m[2])) + "厘米", text)
        def meters(m):
            tail = m[2]
            decimal_digits = "".join(c if c.isdigit() else str(number(c)) for c in tail)
            return str(number(m[1])) + "." + decimal_digits + "米"
        text = re.sub(rf"({num})米([0-9零〇一二两三四五六七八九]{{1,2}})(?![\d{CN}毫厘公])", meters, text)
    text = re.sub(rf"({num})({suffix})半", lambda m: str(number(m[1]) + Decimal(".5")) + m[2], text)
    pattern = rf"(?P<n>{num})\s*(?P<u>{suffix})(?![a-z])"
    if structured and re.fullmatch(num, text):
        return [number(text)]
    matches = list(re.finditer(pattern, text))
    if structured and (len(matches) != 1 or matches[0].span() != (0, len(text))):
        return []
    values = []
    for m in matches:
        prefix = re.split(r"[，,;；。?？]", text[:m.start()])[-1]
        suffix_text = text[m.end():]
        if (re.search(r"不是|并非|不到|不足|至少|大于|小于|不超过|超过|最多|将近|大约|大概|差不多|不满|不够|约", prefix[-5:])
                and not re.search(r"(?:而是|改成|实际是|现在是)$", prefix)):
            continue
        if re.match(r"(?:左右|上下|以下|以上|不到|多一点|出头|以内|开外)", suffix_text):
            continue
        names = list(re.finditer(MEASURE_NAMES, prefix))
        if names and not re.search(fit["hints"], names[-1].group()) and not re.search(
                fit["hints"], prefix[names[-1].end():]):
            continue
        right_name = re.match(rf"(?:是|的)?({MEASURE_NAMES})(?![0-9{CN}])", suffix_text)
        if right_name and not re.search(fit["hints"], right_name[1]):
            continue
        # A range with only a trailing unit represents two competing values.
        pair = re.search(rf"({num})\s*(?:到|至|~|～|或|还是|[-–])\s*$", prefix)
        raw = [m["n"]] if pair is None else [pair[1], m["n"]]
        for v in raw:
            if m["u"] == "个月":
                values.append(number(v) / 12)
            else:
                values.append(number(v) * Decimal(str(unit_map[m["u"]])))
    return values


def wearer_values(question, product, values):
    """In a multi-person question only use a measurement owned by the requested wearer."""
    fit = product["fit"]
    if not PERSON_LABEL.search(fit["label"]):
        return values
    named = set()
    measured = {}
    requested = set()
    opaque = []
    for clause in CLAUSES.split(question):
        mentions = list(PERSON.finditer(clause))
        if not mentions:
            for alias in (product["name"], product["id"], *product["aliases"]):
                clause = clause.replace(norm(alias), "")
            subject = UNNAMED_QUESTION.match(clause.strip())
            if subject and not re.fullmatch(r"(?:这|那|个|把|只|件|双|款|张|它|还|也|能不|到底|到底还|究竟|到底能不能|现在|请问|所以|这样|到底是|到底能|真的|是否)+", subject[1]):
                opaque.append(subject[1])
        for index, match in enumerate(mentions):
            before = clause[:match.start()]
            end = mentions[index + 1].start() if index + 1 < len(mentions) else len(clause)
            after = clause[match.end():end]
            person = re.sub(r"^(?:我们家|我家|咱家|家里的?|[我咱])的?(?=.)", "", match[0])
            if person == "我" and not (SELF_ROLE.match(after) or GIVE_TO.search(before)):
                continue
            if person in ("他", "她"):
                candidates = named - {"我"}
                if len(candidates) == 1:
                    person = next(iter(candidates))
            person = SAME_PERSON.get(person, person)
            named.add(person)
            measured.setdefault(person, []).extend(quantities(after, fit))
            if GIVE_TO.search(before) or ASK_PERSON.search(after):
                requested.add(person)
    # A new name followed by a direct suitability question is a target even
    # when it is an unfamiliar nickname. Repeated named measurements stay usable.
    for subject in opaque:
        if named or not any(subject in clause and quantities(clause, fit) for clause in CLAUSES.split(question)):
            return None
    if len(named) <= 1:
        return values
    # A separated correction, an unowned number or a negation crossing a
    # person's name must not become an apparently exact measurement.
    claimed = Counter(value for numbers in measured.values() for value in numbers)
    if claimed != Counter(values):
        return None
    if len(requested) == 1:
        owned = measured[requested.pop()]
        if owned and all(value in values for value in owned):
            return owned
    return None


def result(action, topic, text, product_id=None, slots=None, missing=(), evidence=()):
    return dict(action=action, topic=topic, text=text, product_id=product_id, slots=slots or {},
                missing=list(missing), evidence=list(evidence))


class ProductGuidance:
    def __init__(self, path=DATA):
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        self.version = data["version"]
        self.products = {}
        self.identifiers = {}
        for row in data["products"]:
            if row["id"] in self.products or not all(row.get(k) for k in ("id", "name", "category")):
                raise ValueError("Guidance products require unique IDs, names and categories")
            row.setdefault("aliases", [])
            fit = row.get("fit")
            if fit and fit["unit"] not in UNITS and not fit.get("unit_factors"):
                raise ValueError(f"Define unit_factors for {row['id']}")
            self.products[row["id"]] = row
            for label in (row["name"], row["id"], *row.get("specific_aliases", [])):
                if label:
                    self.identifiers.setdefault(norm(label), set()).add(row["id"])
        names_by_length = sorted(self.identifiers, key=len, reverse=True)
        self.identified_names = re.compile("|".join(map(re.escape, names_by_length))) if names_by_length else None

    def search(self, query="", category=None):
        if not isinstance(query, str) or len(query) > 160 or (category is not None and not isinstance(category, str)):
            raise CommerceError(400, "invalid_filter", "请提供有效的商品关键词和类目。")
        words = norm(query).split()
        items = []
        for row in self.products.values():
            fields = [row["id"], row["name"], row["category"], *row["aliases"]]
            if (not category or row["category"] == category) and all(w in norm(" ".join(fields)) for w in words):
                items.append({"product_id": row["id"], **{k: row[k] for k in ("name", "category", "aliases")}})
        return {"total": len(items), "items": items, "categories": sorted({r["category"] for r in self.products.values()})}

    def _source(self, product, topic, text):
        return {"id": product["id"] + "/" + topic, "version": self.version, "title": product["name"], "text": text}

    @staticmethod
    def _chart(fit):
        return "；".join(f"{lo}{'–' + str(hi) if hi != lo and hi is not None else ''}"
                        f"{' 及以上' if hi is None else ''} {fit['unit']}：{out}" for lo, hi, out in fit["rows"])

    def evidence(self, reference, version):
        product_id, _, topic = reference.partition("/")
        product = self.products.get(product_id)
        if product is None or version != self.version:
            return None
        bodies = {item["topic"]: item["text"] for item in product.get("details", [])}
        for key in ("spec", "use"):
            if product.get(key):
                bodies[key] = product[key][1]
        if product.get("packing"):
            bodies["packing"] = "该款装箱包含" + product["packing"]
        if product.get("fit"):
            fit = product["fit"]
            bodies["fit"] = fit["label"] + "表。" + self._chart(fit)
        if topic not in bodies:
            return None
        return {**self._source(product, topic, bodies[topic]), "body": bodies[topic]}

    def mentions(self, question):
        return [row["id"] for row in self._match(norm(question))]

    def identifies(self, question):
        return self.identified_names is not None and self.identified_names.search(norm(question)) is not None

    def _match(self, text):
        if not self.identified_names:
            return []
        # Take the full edition name when a newly catalogued sibling starts
        # with its base model's name. Distinct mentions still remain distinct.
        ids = set()
        for match in self.identified_names.finditer(text):
            ids.update(self.identifiers[match[0]])
        exact = [row for key, row in self.products.items() if key in ids]
        rest = self.identified_names.sub(" ", text)
        loose = [row for row in self.products.values() if row not in exact and
                 any(norm(a) in rest for a in (row.get("brand") or row["name"], *row["aliases"]))]
        return exact + loose

    def _fit(self, product, question, slots):
        fit = product["fit"]
        slot, unit = fit["slot"], fit["unit"]
        chart = self._chart(fit)
        source = [self._source(product, "fit", fit["label"] + "表。" + chart)]
        if slot not in slots and PERSON_LABEL.search(fit["label"]) and CURRENT_MEASUREMENT.search(question):
            measured = [clause for clause in CLAUSES.split(question) if quantities(clause, fit)]
            if (any(PAST_MEASUREMENT.search(clause) for clause in measured)
                    and not any(CURRENT_MEASUREMENT.search(clause) and not PAST_MEASUREMENT.search(clause)
                                for clause in measured)):
                return result("clarify", "fit", f"请补充这位使用者当前的{fit['label']}（{unit}）。",
                              product["id"], missing=[slot], evidence=source)
        values = wearer_values(question, product, quantities(question, fit))
        if slot in slots:
            given = slots[slot]
            if type(given) not in (str, int, float) or len(str(given)) > 48:
                raise CommerceError(400, "invalid_slot", "测量值应为数字，或带单位的数值。")
            structured = quantities(norm(str(given)), fit, structured=True)
            if not structured:
                return result("clarify", "fit", f"请确认{fit['label']}，并用 {unit} 填写。",
                              product["id"], missing=[slot], evidence=source)
            if values is not None:
                values.extend(structured)
        if values is None:
            label = re.sub(r"^使用者", "", fit["label"])
            return result("clarify", "fit", f"请确认是谁要使用，再提供对方的{label}（{unit}）。",
                          product["id"], missing=[slot], evidence=source)
        unique = set(values)
        if not unique and re.search(r"尺码表|尺寸表|上限(?:是|为)?多少|(?:最多|最大)(?:能)?(?:承重|装|加|烧|承受)|承重多少|范围是多少|多少(?:岁|周岁)起", question):
            return result("answer", "fit", fit["label"] + "的商品资料为：" + chart + "。", product["id"], evidence=source)
        if len(unique) > 1:
            return result("clarify", "fit", f"当前有多个{fit['label']}数值，请确认要按哪一个判断（{unit}）。",
                          product["id"], missing=[slot], evidence=source)
        if not unique or (min(unique) <= 0 and fit["unit"] != "°C"):
            return result("clarify", "fit", f"请提供{fit['label']}和单位，例如用 {unit} 表示。{chart}。",
                          product["id"], missing=[slot], evidence=source)
        value = unique.pop()
        shown = format(value.normalize(), "f")
        outcome = next((out for lo, hi, out in fit["rows"] if Decimal(str(lo)) <= value and
                        (hi is None or value <= Decimal(str(hi)))), None)
        text = (outcome if outcome else "这个数值不在该款资料列出的适配范围内") + "。"
        return result("answer", "fit", f"{fit['label']} {shown} {unit}。{text}", product["id"],
                      {slot: int(value) if value == value.to_integral() else float(value)}, evidence=source)

    def _clause(self, product, clause, question, slots):
        pid = product["id"]
        output = []
        def add(topic, text):
            output.append(result("answer", topic, text, pid, evidence=[self._source(product, topic, text)]))
        fit = product.get("fit")
        unsupported = re.search(UNKNOWN_SERVICE, clause)
        if unsupported and not re.search(r"怎么(?:用|装|调|操作)|如何(?:使用|安装)|装箱|清单|材质|规格", clause):
            return [result("uncovered", "unknown", f"关于“{clause}”，当前商品资料未提供该项依据，请核对商品说明或联系值班客服。", pid)]
        if product.get("use") and re.search(USE + "|" + product["use"][0], clause):
            add("use", product["use"][1])
        if product.get("spec") and re.search(SPEC + "|" + product["spec"][0], clause):
            add("spec", product["spec"][1])
        if product.get("packing") and re.search(PACKING, clause):
            add("packing", "该款装箱包含" + product["packing"])
        for detail in product.get("details", []):
            if re.search(detail["cues"], clause):
                add(detail["topic"], detail["text"])
        has_fit = fit and (re.search(fit["cues"], clause) or (
            not output and (quantities(clause, fit) or (slots and re.search(r"行吗|合适|可以吗|能用吗", clause)))))
        if has_fit:
            output.append(self._fit(product, question, slots))
        if unsupported or not output:
            output.append(result("uncovered", "unknown", f"关于“{clause}”，该款现有资料没有相应说明，请核对商品说明或联系值班客服。", pid))
        return output

    def answer(self, payload):
        if not isinstance(payload, dict) or set(payload) - {"question", "product_id", "slots"}:
            raise CommerceError(400, "invalid_fields", "请提供问题、可选商品编号和测量值。")
        q = payload.get("question")
        if not isinstance(q, str) or not 1 <= len(q.strip()) <= 1200:
            raise CommerceError(400, "invalid_question", "请输入 1 至 1200 字的问题。")
        text = norm(q)
        matches = self._match(text)
        selected = payload.get("product_id")
        if selected is not None:
            if not isinstance(selected, str) or selected.strip().upper() not in self.products:
                raise CommerceError(404, "product_not_found", "找不到该指导商品。")
            chosen = self.products[selected.strip().upper()]
            if chosen in matches and len(matches) > 1:
                shared = {norm(a) for a in (chosen.get("brand") or chosen["name"], *chosen["aliases"])}
                matches = [r for r in matches if r is chosen or any(
                    norm(a) not in shared and norm(a) in text for a in
                    (r["id"], r["name"], r.get("brand") or r["name"], *r["aliases"], *r.get("specific_aliases", [])))]
            if chosen not in matches:
                matches.append(chosen)
        if len(matches) != 1:
            names = "、".join(r["name"] for r in matches)
            return result("clarify", "product", f"请确认这次咨询的是哪款商品（{names}）。" if names else
                          "请提供商品名称或选择商品编号，以便核对这款的资料。", missing=["product_id"])
        product = matches[0]
        scope = text
        for label in sorted([product["id"], product["name"], *product.get("specific_aliases", [])], key=len, reverse=True):
            scope = scope.replace(norm(label), " ")
        extended_id = re.search(re.escape(norm(product["id"])) + r"(?:[-_][a-z0-9]+|[a-z0-9]+)", text)
        if EDITION.search(scope) or extended_id:
            return result("clarify", "product", "请核对具体款式、型号或批号，并提供对应商品页或包装说明，才能确认这一版的资料。",
                          missing=["product_id"])
        known_names = [product["name"], product["id"], product.get("brand", ""), *product["aliases"]]
        mentioned = "|".join(re.escape(norm(a)) for a in sorted(filter(None, known_names), key=len, reverse=True))
        if re.search(rf"(?:并非|不是|不属于)\s*(?:你家|这家|目录里的|这个品牌的)?(?:{mentioned})", text):
            return result("clarify", "product", "你提到的型号与目录商品不同，请提供实际商品的名称、型号或对应说明。",
                          missing=["product_id"])
        identified = selected or norm(product["id"]) in text or norm(product["name"]) in text or (
            product.get("brand") and norm(product["brand"]) in text) or any(
                norm(alias) in text for alias in product.get("specific_aliases", []))
        unknown_brand = re.search(r"([\u3400-\u9fffA-Za-z0-9]{1,12})牌(?:的)?(?=" + mentioned + ")", text)
        codes = re.findall(r"(?<![a-z0-9])[a-z]{1,12}-?\d{1,6}[a-z]{0,6}(?![a-z0-9])", text)
        known_description = norm(json.dumps(product, ensure_ascii=False))
        # A thread size, paper format or interface rating is not a product model.
        # Explicit model designations still take precedence over such shorthand.
        unfamiliar = [code for code in codes if code not in known_description and (
            re.search(r"(?:型号|款号)\s*[:：]?\s*" + re.escape(code), text) or not
            re.fullmatch(r"m\d{1,2}|[ab][0-6]|ip\d{2}|usb\d|rj(?:11|45)", code))]
        if (unknown_brand and not (product.get("brand") and norm(product["brand"]) in unknown_brand[1])) or (
                unfamiliar):
            return result("clarify", "product", "该品牌或型号没有对应的在册资料，请提供准确型号或核对随附说明。",
                          missing=["product_id"])
        only = re.search(r"(?:我只买|我只问|我只想咨询|我只想问)([^，,。?？!！]{1,30})", text)
        if only and not self._match(only[1]) and not re.fullmatch(r"(?:的|这一款|这个|这款|它|的这款|这件|这把|这双|这个型号|这一款商品)+", only[1]):
            return result("clarify", "product", "请提供要咨询的商品名称或在册编号，再核对对应说明。",
                          missing=["product_id"])
        if re.search(r"别家|其他(?:牌子|品牌|型号)|别的(?:牌子|品牌|型号)|另一个(?:品牌|型号)|通用到|所有品牌|任意品牌|所有的|任何一款|没在.{0,4}目录", text):
            return result("clarify", "product", "不同型号的资料可能不同，请给出需要核对的在册商品编号。",
                          missing=["product_id"])
        if not identified:
            return result("clarify", "product", f"请确认具体品牌和型号。目录里可选{product['name']}（{product['id']}），"
                          "确认后才能核对它的资料。", missing=["product_id"])
        slots = payload.get("slots", {})
        if not isinstance(slots, dict) or set(slots) - {product.get("fit", {}).get("slot")}:
            raise CommerceError(400, "invalid_slot", "测量字段与该款商品不匹配。")
        clauses = [s.strip(" ，,、") for s in CLAUSES.split(text) if s.strip(" ，,、")]
        if len(clauses) > 16:
            raise CommerceError(400, "too_many_parts", "请将问题拆成较少的分问。")
        parts = []
        for clause in clauses or [text]:
            clause_parts = self._clause(product, clause, text, slots)
            if len(clauses) > 1 and all(p["action"] == "uncovered" for p in clause_parts):
                # Bare product mentions, greetings and declared measurements are context for the next question.
                fragment = clause
                for alias in sorted([product["id"], product["name"], product.get("brand", ""), *product["aliases"]], key=len, reverse=True):
                    fragment = fragment.replace(norm(alias), "")
                if re.fullmatch(r"(?:你好|您好|请问|那个|就是|我买了|我买的|我家|我有|这款|这件|这把|这个|那款|啊|呀|呢|的|哈|我看中|想问下|想问一下|\s)*", fragment):
                    continue
                if re.fullmatch(rf"(?:我|我的)?(?:{MEASURE_NAMES})\s*[约大概为是约有\s]*[0-9.{CN}]+(?:cm|mm|kg|厘米|公分|毫米|斤|公斤|米)?", fragment):
                    continue
            for part in clause_parts:
                if not any((p["topic"], p["text"]) == (part["topic"], part["text"]) for p in parts):
                    parts.append(part)
        if not parts:
            return result("clarify", "topic", "想核对这款商品的哪项资料？", product["id"], missing=["question"])
        if len(parts) == 1:
            reply = parts[0]
            if reply["action"] == "answer":
                reply["text"] = product["name"] + "。" + reply["text"]
            return reply
        unresolved = [p for p in parts if p["action"] == "clarify"]
        action = "clarify" if unresolved else "answer" if any(p["action"] == "answer" for p in parts) else "uncovered"
        reply = result(action, "mixed", "\n".join(p["text"] for p in parts), product["id"],
                       {k:v for p in parts for k,v in p["slots"].items()},
                       dict.fromkeys(k for p in parts for k in p["missing"]),
                       {e["id"]:e for p in parts for e in p["evidence"]}.values())
        reply["parts"] = parts
        return reply
