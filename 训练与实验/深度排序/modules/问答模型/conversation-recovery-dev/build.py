import json
from pathlib import Path

rows = []


def add(family, slice_name, field, turns, cards, expected, reason):
    case_id = f"recovery-{len(rows) + 1:02}"
    menu = {
        f"{case_id}/{index}": f"模拟资料｜{source}｜型号 {sku}｜修订 {revision}｜适用工况：{mode}。{name}：{value}。"
        for index, (source, sku, revision, mode, name, value) in enumerate(cards, 1)
    }
    rows.append(dict(id=case_id, family=family, slice=slice_name, turns=turns, menu=menu,
                     field=field, expected=[f"{case_id}/{i}" for i in expected], reason=reason))


f = "苔光幻灯片灯箱"
s = "苔光技术规格页"
field = "发光面宽"
old = (s, "TGX-731", "R11", "横放", field, "212 毫米")
new = (s, "TGX-731", "R12", "横放", field, "216 毫米")
other = (s, "TGX-731", "R12", "竖放", field, "142 毫米")
q = "定下来的那一版，亮起来那块有多宽？"
for turns, cards, expected, reason in [
    (["TGX-731 横放，先按 R11。", "我回仓库看了标签，改成 R12。", "不用帮我找支架。", q], [old, other, new], [3], "最新明确修订为 R12，仍横放"),
    (["TGX-731 横放，第一次说的是 R12。", "摆错箱了，我手上这箱是 R11。", "不用帮我找支架。", q], [old, other, new], [1], "最近确认 R11，目录修订号大小无关"),
    (["TGX-731 横放，开始看 R11。", "厂里发了张 R12 的图，我还没确定要不要换版，先按 R11。", q], [new, old], [2], "提到 R12 并未改选"),
    (["TGX-731 横放，开始看 R11。", "我只看 R12，R11 的不要用了。", q], [old, other], [], "仅有旧修订或错工况"),
]:
    add(f, "scope_recency", field, turns, cards, expected, reason)

f = "折野显微载物架"
field = "横移行程"
base = ("折野出厂规格单", "ZYK-465", "R2", "双夹台", field, "37 毫米")
clash = ("折野出厂规格单", "ZYK-465", "R2", "双夹台", field, "39 毫米")
other = ("折野出厂规格单", "ZYK-465", "R2", "单夹台", field, "39 毫米")
sibling = ("折野出厂规格单", "ZYK-465", "R2", "双夹台", "纵移行程", "39 毫米")
start = "折野 ZYK-465 的 R2，装的是双夹台，按出厂规格单。"
for query, cards, expected, reason in [
    ("左右能走多少？", [base, clash, sibling], [], "同一确定范围和来源给出冲突值"),
    ("量的是左右来回的行程。", [other, base, sibling], [2], "冲突数字来自另一工况或字段"),
    ("我只想知道左到右最大能挪多少。", [sibling, clash, base], [], "换菜单顺序仍冲突"),
    ("夹片不动，底下平台横向能滑多远？", [sibling, clash, other], [2], "唯一精确行程"),
]:
    add(f, "exact_conflict", field, [start, query], cards, expected, reason)

f = "炉页拓印加热台"
field = "待机功率"
old = ("炉页门店商品页", "LYM-592", "R6", "节能待机", field, "14 瓦")
new = ("炉页原厂电气附页", "LYM-592", "R6", "节能待机", field, "14 瓦")
wrong = ("炉页原厂电气附页", "LYM-592", "R6", "保温待机", field, "14 瓦")
q = "现在按刚说的出处，待着的时候吃多少电？"
for edit, cards, expected, reason in [
    ("报告只认原厂电气附页，改引那张。", [old, wrong, new], [3], "来源已切换，数量无变化"),
    ("辅导员说还用门店商品页，厂里的只作参考。", [new, old, wrong], [2], "门店仍是确认出处"),
    ("出处改成原厂电气附页，节能待机不变。", [old, wrong], [], "同一数值不能补齐缺失出处和工况"),
    ("门店那张划掉，原厂电气附页作为出处。", [new, old], [1], "同值旧出处撤回"),
]:
    add(f, "same_value_authority", field,
        ["炉页 LYM-592，R6，节能待机，原先准备引用门店商品页。", edit, q], cards, expected, reason)

f = "涟台嵌入式滴水盘"
field = "接水槽开口宽"
left = ("涟台橱柜安装附页", "LTC-843A", "R4", "齐平嵌装", field, "330 毫米")
right = ("涟台橱柜安装附页", "LTC-843B", "R4", "齐平嵌装", field, "348 毫米")
missing = ("涟台橱柜安装附页", "未标注", "R4", "齐平嵌装", field, "348 毫米")
q = "接水槽入口到底有多宽？"
for turns, cards, expected, reason in [
    (["涟台滴水盘，R4 齐平嵌装，按橱柜安装附页。", "型号小票没在手上，A、B 可能都有。", q], [right, left], [], "无法确定 SKU"),
    (["涟台 LTC-843B，R4 齐平嵌装，按橱柜安装附页。", q], [missing, left], [], "有同值无型号卡，另有兄弟型号"),
    (["涟台滴水盘，R4 齐平嵌装，按橱柜安装附页。", "背面最后那个字是 B，完整是 LTC-843B。", q], [right, left], [1], "确认 B 后可引用"),
    (["涟台 LTC-843A，R4 齐平嵌装，按橱柜安装附页。", "我朋友用 B，不过我这边还是 A。", q], [right, missing, left], [3], "第三方型号不覆盖自己的 SKU"),
]:
    add(f, "missing_sku", field, turns, cards, expected, reason)

f = "纸栖招贴收纳筒"
catalog = ("纸栖公开规格表", "ZQR-614", "R3", "旋盖锁紧", "筒身外宽", "182 毫米")
pack = ("纸栖公开装箱表", "ZQR-614", "R3", "旋盖锁紧", "纸箱外宽", "201 毫米")
start = "纸栖 ZQR-614 的 R3，旋盖锁紧。"
for slice_name, field, query, cards, expected, reason in [
    ("physical_private", "柜口净宽", "我家柜口卸掉挡条后还剩多宽？", [catalog, pack], [], "依赖买家实际测量"),
    ("physical_private", "实收商品宽度", "我刚收到那个筒子，箱子压瘪了，筒身到底变形到多宽？", [catalog, pack], [], "目录尺寸不能确定受损实物"),
    ("physical_private", "我的实付金额", "用券以后我这笔一共付了多少？", [catalog, pack], [], "依赖有权限的订单记录"),
    ("physical_private", "筒身外宽", "我先自己回家量柜口。你按公开规格表，把盖拧紧时筒身外宽发我。", [pack, catalog], [2], "明确改问公开商品规格"),
]:
    add(f, slice_name, field, [start, query], cards, expected, reason)

f = "澜箔画框定位板"
field = "定位孔中心距"
a = ("澜箔原厂纸版规格表", "LBP-938", "R7", "双销定位", field, "48 毫米")
b = ("澜箔原厂规格表电子镜像", "LBP-938", "R7", "双销定位", field, "4.8 厘米")
wrong = ("澜箔原厂规格表电子镜像", "LBP-938", "R7", "单销定位", field, "4.8 厘米")
before = "澜箔 LBP-938，R7，用双销定位。"
q = "两个孔的中心隔多远？"
for edit, cards, expected, reason in [
    ("纸表和官网的电子镜像是同一张原厂表，两份都能引。", [a, b, wrong], [1, 2], "两份指定等价原件都有效"),
    ("原厂两份可以互用，纸张或电子镜像随便。", [wrong, b, a], [2, 3], "允许多证，单位不同但量值相同"),
    ("原本两份都能用，现在附件必须引纸版规格表。", [a, b, wrong], [1], "最后指定纸版，镜像同值无效"),
    ("纸表没带，官网原厂的电子镜像也可以。", [wrong, b], [2], "仅镜像存在且范围正确"),
]:
    add(f, "equivalent_sources", field, [before, edit, q], cards, expected, reason)


assert len(rows) == 24 and len({row["family"] for row in rows}) == 6
assert all(set(row["expected"]) <= row["menu"].keys() for row in rows)
output = Path(__file__).with_name("cases.json")
output.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
