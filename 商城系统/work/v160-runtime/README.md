# ShopFAQ v160 模拟库存改口候选

顾客在同一轮明确把库存查询改为另一个尺码时，系统仅核对更正后的尺码。明确比较两个尺码时继续列出两者。库存快照、日期、型号与尺码检查沿用 v154 的读取器。公开规格选证、登录和售后写入沿用 v154。

真实 HTTP 回放中，v154 和候选均通过原有 23 条和新增 24 条订单、售后与公开选证流程。本轮另加 30 条库存和权限检查，v154 通过 20 条，候选通过 30 条。库存引文可按所返回版本回读，过期版本返回 404。

使用 Python 3.10 以上且已安装 `pdfplumber` 的环境，在候选解压根目录运行 `python start.py`。回归使用各自的新输出目录。

```powershell
python -B work/v152-sim-runtime/replay.py checks/original work/v160-runtime
python -B work/v153-sim-flow/check.py checks/extended --host work/v160-runtime
python -B work/v160-runtime/check.py checks/stock-and-access
```
