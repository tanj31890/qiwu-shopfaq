# 回退评估

回退评估用于复查同一批题目在给定条件下的输出。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `baseline/` | 对照。包含 1 个 JSON 文件。 |
| `baseline-account-followup/` | 对照账号追问。包含 1 个 JSON 文件。 |
| `baseline-private-proof/` | 对照账号内凭据。包含 1 个 JSON 文件。 |
| `final/` | 最终。包含 1 个 JSON 文件。 |
| `final-confirmed/` | 最终已确认。包含 1 个 JSON 文件。 |
| `final-private-proof/` | 最终账号内凭据。包含 1 个 JSON 文件。 |
| `menu-confirmed/` | 菜单已确认。包含 2 个 JSON 文件。 |
| `menu-final/` | 菜单最终。包含 1 个 JSON 文件。 |
| `menu-leaves/` | 菜单末级选项。包含 3 个 JSON 文件。 |
| `release-final/` | 交付最终。包含 1 个 JSON 文件。 |
| `release-menu/` | 交付菜单。包含 3 个 JSON 文件。 |
| `release-private-proof/` | 交付账号内凭据。包含 1 个 JSON 文件。 |
| `clicks.cjs` | Node.js 中的clicks脚本。 |
| `freeze144.py` | 实现本文件所述功能的 Python 模块。 可从 `snapshot` 读取具体处理过程。 |
| `manifest.json` | 清单记录。可查看 `groups`、`dialogues`、`subasks`、`facts`。 |
| `menus.py` | Compare the original answer's rendered controls with a fresh homepage product selection. |
| `new-cases.json` | 新增用例记录。可查看 `id`、`arms`。 |
| `private-controls.json` | 账号内控制条件记录。可查看 `fixture`、`own_id`、`own_customer`、`other_customer`。 |
| `private_followthrough.py` | Separate opened-control diagnostic for a normal signed order after an explicit clarification. |
| `replay144.py` | Score frozen public conversations and exercise private demo accounts over real local HTTP. |
| `source-receipt.json` | 来源收货记录。可查看 `brother-hl-l2405w-print_speed`、`brother-hl-l2460dw-print_speed`、`canon-r50-effective-pixels`、`canon-r50-total-pixels`。 |
| `source_receipt.py` | Check all nine referenced values in the original archived manufacturer documents. |

## 配置与使用

结果文件可直接阅读。复查在线操作时，在仓库根目录准备商城模型，再运行 `python 商城系统/start.py --demo-login --port 18849 --state-dir runs/browser-store`。用浏览器访问本机 18849 端口；独立状态目录保存本次测试订单。
