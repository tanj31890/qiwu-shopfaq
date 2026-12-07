# 购物界面

这里按职责组织购物界面，便于从商城操作找到实现。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `after-sales-interface/` | 售后售后界面。包含 1 个 CSS 文件、1 个 JS 文件。 |
| `product-comparison/` | 商品对比。包含 4 个 PY 文件、1 个 HTML 文件。 |
| `product-dimensions/` | 商品尺寸。包含 5 个 PY 文件、1 个 JS 文件。 |
| `storefront/` | 顾客从这里搜索、筛选、下单与咨询。store.html 和 store.js 负责桌面商城，mobile.html 将同一页面放入可调宽度的手机窗口。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
