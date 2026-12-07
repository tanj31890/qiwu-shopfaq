# 原始资料

商品目录服务用于把商品来源、规格与可查询的资料关联起来。本层保存原始资料材料。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `cisco-cbw150ax.pdf` | 厂商产品资料原文，用于核对规格、功能和适用型号。 |
| `sony-ilce-6400-help.html` | 浏览器页面，内容对应sonyilce6400辅助。 |
| `steelcase-seating-2022-04.pdf` | 厂商产品资料原文，用于核对规格、功能和适用型号。 |
| `steelcase-seating-2026-10.pdf` | 厂商产品资料原文，用于核对规格、功能和适用型号。 |
| `steelcase-series1-ap.html` | 浏览器页面，内容对应steelcaseseries1ap。 |

## 配置与使用

在仓库根目录运行 `python -m pip install -r 商城系统/requirements-model.txt`，首次运行 `python prepare_models.py`，然后执行 `python 商城系统/start.py --demo-login`。打开本机 8761 端口进入商城；同一服务的 /mobile 路径可在电脑上体验手机界面。
