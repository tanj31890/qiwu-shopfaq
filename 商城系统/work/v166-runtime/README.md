# ShopFAQ v166 型号规格与公开库存

一轮咨询中可用分号或问号分隔明确的原厂型号规格与店铺库存问题。例如输入「Canon EOS R50 有效像素是多少；岚湾外套 L 码有库存吗」。有原件匹配的规格与库存按提问顺序展示，分别附原厂规格表和模拟库存快照。库存缺少尺码时，库存项保留补充提示。

解压后使用现有 Python 环境运行 HTTP 复验。

```powershell
python -B work/v166-runtime/check.py checks/manufacturer-stock
```
