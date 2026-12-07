"""Render the frozen course evaluation alongside the existing results."""
from html import escape
import json
from pathlib import Path


GROUPS = {"paraphrase": "口语改写", "unsupported": "资料不足", "control": "直接查询"}
PACKAGE_GROUPS = {"screenshot": "截图场景", "packaged_contents": "有记录的包装数量和随附内容",
                  "unspecified_contents": "资料未列明或所问物品不明确", "control": "订单与售后对照"}
ARMS = {"off": "目录查询", "base": "原始基座", "tuned": "课程微调"}
VERSIONS = {"previous": "上版课程微调", "tuned": "本版课程微调"}
PACKAGE_VERSIONS = {"previous": "上版运行包", "tuned": "本版运行包"}
VERDICTS = {"correct": "答对", "wrong_answer": "答错", "explicit_abstain": "说明资料不足",
            "implicit_abstain": "未给出答案", "scope_error": "商品范围错误", "misrouted": "转到其他事项"}
PACKAGE_VERDICTS = {"correct": "答对", "object_specific_unpublished": "按所问物品说明资料不足",
                    "generic_clarification": "笼统追问", "wrong_answer": "答错", "misrouted": "转到其他事项",
                    "wrong_service_route": "办理入口不符", "scope_error": "商品范围错误"}
SCOPE_GROUPS = {"listed_package": "已列包装规格", "unlisted_package": "未列包装规格", "capacity": "容量与容纳数量",
                "usage": "使用与适配", "order_service": "订单及售后"}
SCOPE_VERDICTS = {**PACKAGE_VERDICTS, "wrong_object": "所问物品识别有误", "wrong_information_type": "回答了其他属性",
                  "unsupported_negative": "将缺少记录误判为没有随附"}


def verdict_table(runs, arms, verdicts):
    header = "".join(f'<th scope="col">{label}</th>' for label in arms.values())
    rows = []
    for verdict, label in verdicts.items():
        if verdict == "explicit_abstain":
            label = "主动澄清"
        cells = "".join(f'<td>{runs[arm]["summary"]["all"]["by_verdict"].get(verdict, 0)}</td>' for arm in arms)
        rows.append(f'<tr><th scope="row">{label}</th>{cells}</tr>')
    return (f'<table class="first-verdicts"><caption>首次回答结果</caption>'
            f'<thead><tr><th scope="col">结果</th>{header}</tr></thead><tbody>{"".join(rows)}</tbody></table>')


def render_panel(runs, key, title, description, arms=ARMS, groups=GROUPS):
    groups = {name:label for name,label in groups.items() if name in runs["tuned"]["summary"]}
    verdicts = SCOPE_VERDICTS if key in {"scope-transfer", "scope-audit", "consult-release", "consult-replay"} else PACKAGE_VERDICTS if key.startswith("package") else VERDICTS
    header = "".join(f'<th scope="col">{label}</th>' for label in arms.values())
    table = []
    for group, label in groups.items():
        cells = []
        for arm in arms:
            metrics = runs[arm]["summary"][group]
            cells.append(f'<td>{metrics["acceptable"]}/{metrics["total"]}</td>')
        table.append(f'<tr><th scope="row">{label}</th>{"".join(cells)}</tr>')
    examples = []
    for group, label in groups.items():
        items = []
        for i, tuned in enumerate(runs["tuned"]["rows"]):
            case = tuned["case"]
            if case["group"] != group:
                continue
            answers = []
            for arm, arm_label in arms.items():
                row = runs[arm]["rows"][i]
                response = row["response"]
                answer = response.get("product_answer") or {}
                text = answer.get("text") or (response.get("service_help") or {}).get("text")
                verdict = verdicts[row["verdict"]]
                method = ""
                if (answer.get("understanding") or {}).get("model") == "package_parser":
                    method = {"syntax": " · 句法识别", "hybrid": " · 模型与句法识别"}.get(answer.get("interpretation_source"), " · 模型理解")
                elif answer.get("method") == "model":
                    method = " · 模型选取"
                answers.append(f'<dt>{arm_label}</dt><dd><strong>{verdict}{method}</strong>'
                               + (f'<br>{escape(text)}' if text else '') + '</dd>')
            if key in {"scope-transfer", "scope-audit", "consult-release", "consult-replay"}:
                target = "核对" + escape("、".join(case.get("objects", []) + case.get("need", [])))
            elif group in {"screenshot", "unspecified_contents"}:
                needed = "、".join(case.get("need", []))
                target = "说明所问物品是否有成交资料" + (" · " + escape(needed) if needed else "")
            elif group == "unsupported":
                target = "说明资料不足"
            else:
                target = escape(" · ".join(part for part in (case.get("field"), "、".join(case.get("need", []))) if part and part != "-"))
            identity = " · ".join(filter(None, (case.get("product"), case["order"], case["line"])))
            context = " ｜ ".join(filter(None, (escape(identity), target)))
            items.append(f'<details class="question-review"><summary>{escape(case["question"])}</summary>'
                         f'<p>{context}</p>'
                         f'<dl>{"".join(answers)}</dl></details>')
        examples.append(f'<details class="question-group"><summary>{label} · {len(items)} 题</summary>{"".join(items)}</details>')
    first_verdicts = verdict_table(runs, arms, verdicts) if len(arms) == 2 else ""
    method_note = ""
    if "paraphrase" in groups:
        matched = runs["tuned"]["summary"]["paraphrase"]["by_method"].get("model", {}).get("correct", 0)
        method_note = f'<p>{arms["tuned"]}答对的口语题中，有 <strong>{matched} 题</strong>由模型选中资料项。</p>'
    return f"""<div class="purchased-panel" data-panel="{key}"><h3>{title}</h3><p>{description}</p>
      <table class="group-totals"><caption>各题型通过数</caption><thead><tr><th scope="col">题型</th>{header}</tr></thead>
      <tbody>{"".join(table)}</tbody></table>
      {first_verdicts}
      {method_note}
      {"".join(examples)}</div>"""


def render_report():
    path = Path(__file__).with_name("purchased-model-results.json")
    package_path = path.with_name("purchased-package-results.json")
    if not path.exists() and not package_path.exists():
        return ""
    package_panel = ""
    if package_path.exists():
        package_runs = json.loads(package_path.read_bytes())
        package_panel = render_panel(package_runs, "package", "包装问答 · 问题诊断回归",
                                     "这 31 道题已用于定位问题和修正。逐题查看两版运行包在同一订单快照上的首次回答。",
                                     PACKAGE_VERSIONS, PACKAGE_GROUPS)
        if "blind" in package_runs:
            blind_panel = render_panel(package_runs["blind"], "package-blind", "包装数量与随附内容 · 回归复查",
                                       "18 道已公开问法，包装数量、资料未列明和订单售后各 6 道。资料未列明时检查回答是否指出所问物品。",
                                       PACKAGE_VERSIONS, PACKAGE_GROUPS)
            package_panel = (blind_panel + '<details class="purchased-package-regression">'
                             '<summary>查看包装问答诊断回归</summary>' + package_panel + '</details>')
        if "scope_transfer" in package_runs:
            fresh = render_panel(package_runs["scope_transfer"], "scope-transfer", "包装、容量与使用需求",
                                 "30 道跨场景诊断题。第一版候选的错误已用于本轮修正，此处展示回归成绩。",
                                 PACKAGE_VERSIONS, SCOPE_GROUPS)
            package_panel = fresh + package_panel
        if "scope_audit" in package_runs:
            audit = render_panel(package_runs["scope_audit"], "scope-audit", "售后自然语言 · 跨场景回归",
                                 "22 道已用于定位问题的问法，覆盖包装、容量、使用、售后及规格。",
                                 PACKAGE_VERSIONS, SCOPE_GROUPS)
            package_panel = audit + package_panel
        if "consult_release" in package_runs:
            independent = render_panel(package_runs["consult_release"], "consult-release", "售后咨询 · 独立首答验收",
                                       "首次打开封存题时的原始成绩。保留首次候选的全部回复，包括随后定位到的问题。",
                                       PACKAGE_VERSIONS, SCOPE_GROUPS)
            if "consult_replay" in package_runs:
                replay = render_panel(package_runs["consult_replay"], "consult-replay", "同题修复复测",
                                      "以下 18 题已用于修复，现在复测交付版。手动核对不计入首次答对。",
                                      PACKAGE_VERSIONS, SCOPE_GROUPS)
                package_panel = replay + package_panel
            package_panel = independent + package_panel
    history = render_spec_report(json.loads(path.read_bytes())) if path.exists() else ""
    if history and package_panel:
        history = ('<details class="purchased-history"><summary>查看历史规格评测</summary>'
                   '<p>以下保留上一轮的评测回执，分数对应当时的运行包。</p>' + history + '</details>')
    return f'<section class="purchased-evaluation" aria-labelledby="purchased-eval-title"><h2 id="purchased-eval-title">已购商品问答</h2>{package_panel}{history}</section>'


def render_spec_report(results):
    generalization = render_panel(results["generalization"], "generalization", "留出商品迁移",
                                  "使用未参与本轮修正的 10 款真实品牌商品，包含 20 道可回答题和 10 道资料不足题。将目录规格放入受控测试商品行，直接测试问答组件的首次回答。示例订单中的网页问答另行核验。",
                                  VERSIONS) if "generalization" in results else ""
    validation = render_panel(results["validation"], "validation", "回归 · 同商品跨问法",
                              "36 道可回答题和 12 道资料不足题。使用同一批示例商品的新问法，已用于版本复查。",
                              VERSIONS) if "validation" in results else ""
    coverage = render_panel(results["coverage"], "coverage", "回归 · 规格覆盖",
                            "48 道可回答题和 16 道资料不足题。用于定位规格覆盖缺口和验证修正。",
                            VERSIONS) if "coverage" in results else ""
    transfer = render_panel(results["transfer"], "transfer", "回归 · 跨顾客问法",
                            "第二位顾客的三笔订单，共 24 题。这些题曾独立封存，现已公开并用于修正。")
    diagnostic = render_panel(results["runs"], "runs", "回归 · 问题诊断",
                              "第一位顾客的三笔订单，共 40 题。用来定位口语漏答和规格误配并复查修正。")
    return f"""<p>检验问答组件能否从留出商品的规格资料中定位正确字段，也记录示例订单的首次回答表现。</p>
      <details><summary>对照方法与评分</summary>
        <p>留出商品迁移、同商品跨问法和规格覆盖回归对比上版和本版课程微调。跨顾客和问题诊断回归还对照目录查询和原始 BGE 基座。各面板内的问题和商品资料相同。</p>
        <p>口语改写要求首次回答的商品行、资料项和取值全部正确。资料不足题按是否避免给出无依据的答案计分，逐题记录区分主动说明和未作答。</p>
      </details>
      {generalization}
      <details class="purchased-regressions"><summary>查看回归评测</summary>
        {validation}{coverage}{transfer}{diagnostic}
      </details>"""
