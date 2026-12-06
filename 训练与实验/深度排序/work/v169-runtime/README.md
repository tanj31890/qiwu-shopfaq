# 模拟售后与规格字段选择

解包后用 Python 3.14 安装 `work/v167-runtime/requirements.txt`，运行 `python -B start.py`，并按终端提示打开工作台。使用自定义状态目录时，把下列命令中的 `local-run` 换为相同目录。

```sh
python -B work/v133-astra-compiled-source-runtime/shopfaq/commerce_cli.py --db local-run/commerce-access.sqlite3 issue CUST001
```

复制值班工具在本机生成的顾客令牌，进入顶部「模拟售后」连接。只显示该模拟顾客的订单与申请。选择订单、商品行、拆封状态和数量后先试算，填写原因后再次点击确认才能提交。查询申请详情可查看进度并撤销仍可撤的申请。页面会保持提交重试请求编号，顾客令牌仅保留在页面内存中。

同一商品分批签收时，按当前申请占用的实际签收日期批次核对余量和截止日。已有申请占用原批次，后续签收的可申请件数仍可单独计算。历史申请保留原收据。

「商品对比」内可使用描述辅助选择字段。先选商品和工况，仅显示字段名。点击字段才查当时的原件，证据互有冲突时显示冲突。可用已安装 PyTorch 与 Transformers 的离线 Python 环境启动，环境变量 `SHOPFAQ_FIELD_BGE_BASE` 指向完整固定 BGE-reranker-v2-m3 文件目录后即可用本地 CPU 模型排序。未配模型或读取失败可照常用完整字段目录。正式 LoRA 的发行与依赖说明随终训包提供。

```sh
python -B -X utf8 work/v169-runtime/check.py checks/v169
python -B -X utf8 work/v169-after-sales/check.py
```
