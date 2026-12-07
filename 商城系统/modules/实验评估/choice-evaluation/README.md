# 选择评估

选择评估用于复查同一批题目在给定条件下的输出。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `baseline/` | 对照。按接口响应等内容分目录查看。 |
| `final/` | 最终。按接口响应等内容分目录查看。 |
| `routing-default/` | 分流默认。按接口响应等内容分目录查看。 |
| `corpus_check.py` | Report only aggregate development overlap; the sealed test never enters a training job. |
| `diagnostic.py` | Post-opening, browser-faithful transport and signed-sibling replay on a separate frozen host. |
| `evaluate.py` | Run both HTTP entry points on real conversation histories and signed product-page context. |
| `freeze.json` | 冻结记录。可查看 `panel`、`facts`、`checked`、`goal`。 |
| `freeze.py` | Verify held-out conversations, the official originals and their printed table cells. |
| `panel.json` | 题组记录。可查看 `group`、`setup`、`arms`。 |
| `pins-pre.json` | 配置前置记录。可查看 `path`。 |
| `supplemental-overlap.json` | 数据记录。 |
| `trace_host.py` | Observation-only diagnostics on the pinned host; no user text or signed tokens in its log. |

## 配置与使用

结果文件可直接阅读。复查在线操作时，在仓库根目录准备商城模型，再运行 `python 商城系统/start.py --demo-login --port 18849 --state-dir runs/browser-store`。用浏览器访问本机 18849 端口；独立状态目录保存本次测试订单。
