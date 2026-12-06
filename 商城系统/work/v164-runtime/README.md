# ShopFAQ v164 同轮查询售后进度

登录后，同一轮可以分别查当前售后申请进度、订单状态和公开库存，并打开待确认的人工客服入口。系统按提问顺序显示各项。订单号可来自问句或已选订单。库存缺少款式或尺码时，售后结果仍可显示。

访客可以查公开库存，并获得登录核对售后、订单的提示。登录查询会检查所有明确的订单号，仅在选定同一笔本人订单后核对私人记录。一串未知售后编号不会回填同订单的其他记录。昨天或前天的售后状态缺少快照时，给出缺证提示。售后状态读取始终使用当前模拟记录，不会提交或撤销申请，也不会提交人工工单。

解压后在根目录用安装了 `pdfplumber` 的 Python 3.10 或更新版本运行。可用下列命令复验，每次使用新输出目录。

```powershell
python -B start.py
python -B work/v164-runtime/check.py checks/after-sales
python -B work/v163-runtime/check.py checks/three-requests --host work/v164-runtime
python -B work/v162-runtime/check.py checks/mixed-stock --host work/v164-runtime
python -B work/v161-runtime/check.py checks/stock-followups --host work/v164-runtime
python -B work/v160-runtime/check.py checks/stock-and-access --host work/v164-runtime
python -B work/v152-sim-runtime/replay.py checks/original work/v164-runtime
python -B work/v153-sim-flow/check.py checks/extended --host work/v164-runtime
```
