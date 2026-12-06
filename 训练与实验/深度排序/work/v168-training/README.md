# ShopFAQ v168 模拟店铺与终训验收

## 课程运行

在「商品对比」用净宽、净高、净深核对是否能放下，可指定每侧余量和保持直立的水平旋转。单轴项目改为「单项尺寸是否超限」，避免把一条规格当作整件适配结论。核对采用当前商品和工况的外廓原件。已确认的维度足以排除所有允许摆法时，可说明不适配。否则资料不全或冲突时先提示需要核对。实物变形、门洞与安装路径单独确认。[商品对比](../v168-runtime/README.md)

规格证据 Python 接口单独验收。买家明确更正型号、修订、来源或工况后，点选只取新范围里的当前资料。旧资料保留但新资料撤下、冲突或改口尚未确认时，先澄清。四个独立模拟家族的 24 项抽查由 v166 的 13/24 提升至 24/24。原有 300 项和额外五项实物、订单等边界检查通过。商品对比页与规格证据验收接口各有对应的测试入口。[四家族抽查](../v168-data/README.md)

## 数据与模型

- 保留 v167 的全部拟合资产。在 20 个已有拟合家族中对同一菜单构造双向改口和目标证据撤下，新增 120 段三轮对话、240 个排序组。每组仍用原始资料卡，有证与缺证各 120 组，覆盖 SKU、修订、工况和来源。全量 **53,700 个训练组、924 个校准与开发组、355,762 张证据卡**。新增 1,080 个配对用固定分词器编码，无截断，最长 162 tokens。
- 两套模型盲测保持封存，共 256 条、33 个商品家族。仅用公开输入复核与拟合数据的家族、型号、末问和完整对话，未发现重叠。独立新增的 24 项改口属于开发验收，由公开资料核对，可重复运行。
- 旧评分器允许总体提升掩盖补充盘的大幅退步，也允许简单拒答导致有证覆盖大幅下降。新评分在保留原有安全和总体改进要求的基础上，分别约束两套盲测及合并盘的正确有证点击覆盖、字段命中、目标有证边界及配对表现。两类合成假通过均被拒，正常提升且补充盘持平的对照通过。[模型验收政策](../v168-model/README.md)

## 正式训练

继续从真实 v151 LoRA 热启动，BGE-reranker-v2-m3，单张 107 A100，BF16，有效批量 24，两轮 **4,476 步**。按实际探针选择吞吐最快且显存稳定的微批。沿用持久化检查点、租期交接和终点核验。候选完成后用冻结 BGE、v151、v168 三臂对比。实际 v151 权重核验、GPU 吞吐及 CUDA 续跑以 107 启动探针为准。用户批准前不启动正式实验。

```sh
python -B work/v168-training/check.py --base "$BASE"
python -B work/v168-scope/check.py
python -B work/v168-model/check_quality.py
python -B work/v168-training/plan.py --base "$BASE" --adapter "$V151"
bash work/v168-training/run107.sh "$PYTHON" "$BASE" "$V151" "$RUN" "$APPROVAL" "$LEASE_END_EPOCH"
python -B work/v168-training/postflight.py predict --base "$BASE" --incumbent "$V151" --candidate "$RUN/selected.pt" --out "$RUN/predictions.json" --receipt "$RUN/prediction-receipt.json" --device cuda
python -B work/v168-training/postflight.py grade --predictions "$RUN/predictions.json" --receipt "$RUN/prediction-receipt.json" --out "$RUN/grade.json"
```

终训批准记录绑定 `shopfaq-v168-final-training` 范围、本版计划散列和绝对截止时间。[批准记录字段说明](../v167-training/README.md)

此前 107 的 v151 权重位于 `~/shopfaq107/runs/v151/selected.pt`。真实训练前核验该处权重与回执。
