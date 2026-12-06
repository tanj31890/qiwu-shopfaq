# ShopFAQ v163 三项混合会话

同轮分别查库存、查明确编号的订单状态、转人工时，模拟店铺按原请求顺序展示三项。未知尺码或款式会触发库存追问，已授权订单状态和待确认转人工仍单独展示。库存日期缺乏快照时，该项说明缺证。

访客看到公开库存、登录选单提示和待确认模拟工单入口。登录顾客只读取本人订单，转人工动作仍需单独确认。聊天请求不会写入工单。

安装带 pdfplumber 的 Python 3.10 或更高版本。在解压目录运行：

```powershell
python -B start.py
python -B work/v163-runtime/check.py checks/three-requests
python -B work/v162-runtime/check.py checks/mixed-stock --host work/v163-runtime
python -B work/v161-runtime/check.py checks/stock-followups --host work/v163-runtime
python -B work/v160-runtime/check.py checks/stock-and-access --host work/v163-runtime
python -B work/v152-sim-runtime/replay.py checks/original work/v163-runtime
python -B work/v153-sim-flow/check.py checks/extended --host work/v163-runtime
```
