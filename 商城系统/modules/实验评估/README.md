# 实验评估

这里按职责组织实验评估，便于从商城操作找到实现。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `catalogue-independent-certified/` | 商品目录独立核实。包含 2 个 JSON 文件。 |
| `catalogue-open-archive-check/` | 商品目录开放归档检查。包含 2 个 PY 文件、1 个 JSON 文件。 |
| `choice-evaluation/` | 选择评估。包含 5 个 PY 文件、4 个 JSON 文件。 |
| `conversation-alias-panel/` | 对话别名题组。包含 1 个 JSON 文件。 |
| `conversation-memory-panel/` | 对话记忆题组。包含 1 个 JSON 文件。 |
| `conversation-scope-transfer-result/` | 对话范围迁移结果。包含 1 个 JSON 文件。 |
| `evidence-external-acceptance/` | 证据外部验收。包含 2 个 PY 文件。 |
| `fallback-evaluation/` | 回退评估。包含 5 个 PY 文件、4 个 JSON 文件。 |
| `field-selection/` | 字段选择。包含 1 个 PT 文件、1 个 JSON 文件。 |
| `logistics-state-evaluation/` | 物流状态评估。包含 4 个 PY 文件、3 个 JSON 文件。 |
| `packaging-eval/` | 包装评测。包含 1 个 PY 文件、1 个 JSON 文件。 |
| `reference-independent-baseline/` | 参考独立对照。包含 1 个 PY 文件。 |
| `refund-interface-evaluation/` | 退款界面评估。包含 4 个 JSON 文件、3 个 PY 文件。 |
| `refund-ux-confirm/` | 退款交互确认。包含 3 个 JSON 文件、1 个 PY 文件。 |
| `routing-evaluation/` | 分流评估。包含 2 个 JSON 文件、1 个 PY 文件。 |
| `space-tests/` | 空间测试。包含 1 个 PY 文件。 |
| `spans-oracle/` | 文本片段标注参照。按回执等内容分目录查看。 |

## 配置与使用

结果文件可直接阅读。复查在线操作时，在仓库根目录准备商城模型，再运行 `python 商城系统/start.py --demo-login --port 18849 --state-dir runs/browser-store`。用浏览器访问本机 18849 端口；独立状态目录保存本次测试订单。
