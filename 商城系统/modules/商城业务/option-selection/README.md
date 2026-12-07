# 选项选择

选项选择用于处理商品选择、交易状态与顾客操作。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `default-final/` | 默认最终。按接口响应等内容分目录查看。 |
| `final/` | 最终。按接口响应等内容分目录查看。 |
| `previous/` | 对照。按接口响应等内容分目录查看。 |
| `previous-final/` | 对照最终。按接口响应等内容分目录查看。 |
| `routing-default/` | 分流默认。按接口响应等内容分目录查看。 |
| `compare.py` | Summarize the pinned one-shot receipts without exporting buyer utterances. |
| `comparison.json` | 对比记录。可查看 `files_remained_identical`、`runs`。 |
| `evaluate_choice.py` | New sealed test for first replies and actual, single-thread task completion. |
| `lock.json` | 锁定记录。可查看 `scorer`、`inherited_scorer`、`facts`、`comparison`。 |
| `panel.json` | 题组记录。可查看 `group`、`setup`、`arms`。 |
| `pins-pre.json` | 配置前置记录。可查看 `path`。 |
| `protocol-.json` | 协议记录。可查看 `panel`、`scorer`、`prior`、`reason`。 |
| `scorer_.py` | New sealed test for first replies and actual, single-thread task completion. |
| `seal.py` | 封存的 Python 实现。 可从 `panel`、`seal` 读取具体处理过程。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
