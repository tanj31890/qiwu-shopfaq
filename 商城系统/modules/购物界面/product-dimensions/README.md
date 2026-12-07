# 商品尺寸

商品尺寸用于把商品选择、咨询和订单操作呈现在浏览器中。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `check.py` | 检查的 Python 实现。 |
| `compare.html` | 浏览器页面，内容对应比较。 |
| `compare.js` | 浏览器中的比较逻辑。 |
| `host.py` | Install the expanded comparison module on the established local storefront. |
| `sim_dimensions.py` | Add version-specific outer dimensions to existing simulated retail sheets. |
| `space.py` | Check upright fit using only applicable, current outer dimensions. |
| `space_detail.py` | 空间详情的 Python 实现。 可从 `millimetres`、`evaluate` 读取具体处理过程。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
