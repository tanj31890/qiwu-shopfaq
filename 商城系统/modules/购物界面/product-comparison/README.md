# 商品对比

商品对比用于把商品选择、咨询和订单操作呈现在浏览器中。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `catalogue.py` | Versioned fixture sheets for the local simulated comparison counter. |
| `check.py` | Validate the local simulated comparison endpoint and independent engine fixtures. |
| `compare.html` | 浏览器页面，内容对应比较。 |
| `compare.js` | 浏览器中的比较逻辑。 |
| `comparison.py` | Answer independent, explicitly scoped questions from simulated product documents. |
| `host.py` | Add the read-only comparison counter to the bundled local workbench. |
| `requirements.txt` | 依赖的文本资料。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
