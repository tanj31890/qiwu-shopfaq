# 配送

配送用于处理商品选择、交易状态与顾客操作。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `browser.cjs` | Node.js 中的浏览器脚本。 |
| `check_release.py` | Test the unpacked app, fresh public cases, and the offline training command. |
| `frozen-probe.json` | 冻结探查记录。可查看 `web_ui`、`browser_mixed_question_verified`、`clean_training_reproduced`、`opened`。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
