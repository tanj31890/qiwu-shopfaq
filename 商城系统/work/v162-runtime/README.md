# ShopFAQ v162 混合业务运行候选

在一条消息中独立询问库存和明确编号的订单状态时，登录顾客可看到两项结果。订单身份校验仍由原接口处理。匿名会话可以看到公开库存，并收到登录与选单指引。

同时查库存并要求转人工时，公开聊天返回库存和待确认的模拟工单入口。顾客会话沿用原订单选择和提交确认流程。发送聊天消息不会创建工单。

使用带 `pdfplumber` 的 Python 3.10 或更高版本，在解压目录运行 `python start.py`。下列回放须使用新的输出目录。

```powershell
python -B work/v162-runtime/check.py checks/mixed-stock
python -B work/v161-runtime/check.py checks/stock-followups --host work/v162-runtime
python -B work/v160-runtime/check.py checks/stock-and-access --host work/v162-runtime
python -B work/v152-sim-runtime/replay.py checks/original work/v162-runtime
python -B work/v153-sim-flow/check.py checks/extended --host work/v162-runtime
```
