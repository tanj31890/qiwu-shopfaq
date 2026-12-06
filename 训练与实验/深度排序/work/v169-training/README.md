# ShopFAQ v169 模拟店铺与终训

## 课程运行

工作台增加「模拟售后」。本机模拟顾客能选择本人订单和商品行，试算，确认提交，查询进度及撤销。重复提交的请求编号沿用同一申请。两批签收时分别核对可申请件数与期限。使用 v168 已存售后记录复验了跨批次、并发提交、新旧申请撤销和截止日边界。[运行及本地顾客用法](../v169-runtime/README.md)

商品对比增加描述辅助字段选择。相同商品及工况下，首轮只列字段名称，顾客点选后读取当前资料。配置固定基座可在本机用 BGE 排序，默认目录可直接使用。23 条公开开发描述中，冻结 BGE 在 21 条将目标排在首位，共字基线 16 条。该结果是冻结模型的课程开发检查。正式候选权重仍等训练、盲测和小范围发布核验。[模型入口与核验](../v169-model/README.md)

## 数据与模型

- v168 的模型输入只保留最近三条历史和每条末尾 90 字符。独立编写的四个模拟商品家族中，八段对话形成四对不同请求，但枚举的八组同卡输入全部撞成完全相同的 BGE 编码。v169 保留相关的早期和长来话片段，四对均已在固定分词器实测可区分。这个结果验证了输入信息进入模型。[独立输入挑战](../v169-data/README.md)
- 在已有拟合家族中补入 120 段带插话或长轮次的改口对话，240 个有证与缺证组。累计 **53,940 个训练组、924 个校准与开发组**。新增 1,080 个查询与证据配对最长 228 tokens，未达到 256 tokens 截断阈值。256 条模型盲测继续封存，公开输入与拟合无家族、型号、末问或完整会话重叠。
- GPU 探针、拟合、校准及三臂正式比较使用同一份历史投影。训练结束时核验写入权重时使用的入口源码、数据、计划和选择步骤。小型 CPU 模型实跑四步，在第 2 步中断后继续，与不间断运行的选中张量逐位一致。模拟导出中断后，重新导出无需增加优化器更新。

## 107 正式运行

复用既有 v151 LoRA 和固定 BGE-reranker-v2-m3 基座，单张 A100，BF16，有效批量 24，两轮 **4,496 步**。租期续接沿用同一运行目录。真实基座和 v151 权重在 107 启动前核验。用户批准前不启动训练；本地验收成绩和冻结模型成绩不计入拟合候选的盲评。

```sh
python -B work/v169-training/check.py --base "$BASE"
python -B work/v169-training/plan.py --base "$BASE" --adapter "$V151"
bash work/v169-training/run107.sh "$PYTHON" "$BASE" "$V151" "$RUN" "$APPROVAL" "$LEASE_END_EPOCH"
python -B work/v169-training/postflight.py predict --base "$BASE" --incumbent "$V151" --candidate "$RUN/selected.pt" --out "$RUN/predictions.json" --receipt "$RUN/prediction-receipt.json" --device cuda
python -B work/v169-training/postflight.py grade --predictions "$RUN/predictions.json" --receipt "$RUN/prediction-receipt.json" --out "$RUN/grade.json"
```

正式训练批准记录使用 `shopfaq-v169-final-training` 和实际计划散列。分面板验收沿用 v168 的安全、正确覆盖和不退化要求，通过后还需按字段入口自己的发行要求核验实际工作台表现。
