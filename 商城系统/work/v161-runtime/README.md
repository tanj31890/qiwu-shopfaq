# ShopFAQ v161 模拟库存多轮续问候选

公开聊天中，先明确查询某款商品库存，随后用“L 码呢”或“改查 L 码库存”等简短句子，可以继续查同一款的库存。明确更换款式时，以最近可独立核对的款式为准。续问仍按原模拟快照校验所问尺码、日期和引文。追问涉及未登记尺码、当前款式有冲突或中间换了话题时，不会把早前的库存值当作这次的答案。

解压后，在安装 `pdfplumber` 的 Python 3.10 或更高版本运行 `python start.py`。用新的输出目录执行回放。

```powershell
python -B work/v161-runtime/check.py checks/stock-followups
python -B work/v160-runtime/check.py checks/stock-and-access --host work/v161-runtime
python -B work/v152-sim-runtime/replay.py checks/original work/v161-runtime
python -B work/v153-sim-flow/check.py checks/extended --host work/v161-runtime
```
