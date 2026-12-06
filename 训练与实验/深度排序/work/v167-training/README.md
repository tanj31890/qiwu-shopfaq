# ShopFAQ v167 模拟店铺交付与终训验收

## 课程运行版

工作台增加「商品对比」。在模拟商品目录中选择商品、工况与资料字段，可同批核对多项规格、尺寸差、包装数量、接口和配装容量。数值用毫米或整数件数计算。每项独立返回引用、缺证或冲突。访问商品对比无需读取账户、订单或写入售后记录。

- 课程程序从空目录解包，继承 237 项 HTTP 检查及两条引用入口各 149 项查验。新增九项组合操作，在游客和两个模拟账户复验八项相同业务结果，并拒绝九种错误请求。
- 独立作者编写的六个公开结构化场景通过 31 项。v166 的 16 段公开开发对话，经显式选择商品、工况、字段并转录公开证据后，旧评分器通过 32/32 项。两批为工程验收，第二批含已知测试问题的人工菜单映射。计算执行器与课程的证据排序器职责不同。[组合操作说明](../v167-runtime/README.md)

## 模型数据与独立验收

- 保留已有模型与训练数据。新增 20 个模拟商品家族、60 种手写追问和 120 个训练组，正反各半。正例共用菜单，反例只换掉目标原件。20 组相邻修订的数值跨单位等价，训练模型按修订和工况判断，降低只凭数值或词面匹配的错引。全量 53,460 训练组、924 校准与开发组、355,762 张证据卡。全量构建从空目录复验。基座分词器检查新增 480 个查询与证据配对，最长 141 tokens，全部保留在 256 tokens 以内。[数据说明](../v167-data/README.md)
- 保留 33 个家族的 256 条盲测和 v166 的 216 个全字段校准选择。公开数据完成零重叠审计和 536 项候选构造。标签在预测封存后读取，固定比较冻结 BGE、v151 与新版本，同时检查有证覆盖与无证答复。[隔离审计](../v167-data/disjointness.json)

## 107 正式训练

计划复用 v151 的 LoRA 适配器与已固定的 BGE-reranker-v2-m3 基座，有效批量 24、BF16、两轮共 4,456 步。单张 80 GB A100 测试相同工作量下微批 8、12、24 的实际吞吐与峰值显存，选用最快的稳定配置。每 50 步写可核验检查点。租期届满可在新分配中使用同一训练目录继续。

v166 的启动器会把旧 CPU 小样误判为正式结果，也会在训练进程零退出但没有选中权重时返回成功。v167 绑定资料、微批、训练步数、真正的终点检查点和选中张量，核验后原子生成 `completion.json`。真实四步 CPU 小模型验证了中断续跑和损坏导出后零新增步恢复。两项 Bash 进程反例由旧版退出码 0 改为新版退出码 1。训后评分入口复验完成收据。[训练交付复验](../v167-trainfix/README.md)

真实 v151 列在此前 107 路径 `~/shopfaq107/runs/v151/selected.pt`。本地核验了基座的六个文件，107 上真实 v151 权重与收据由 `plan.py` 在启动前载入检查。本轮没有消耗 GPU，耗时、CUDA 续接和盲测分数尚待确认。

从解包后的项目根目录执行，配置、数据、基座和热启动权重共同确定批准散列。

```sh
python -B work/v167-training/check.py
python -B work/v167-training/check_encoding.py "$BASE"
python -B work/v167-training/plan.py --base "$BASE" --adapter "$V151"
bash work/v167-training/run107.sh "$PYTHON" "$BASE" "$V151" "$RUN" "$APPROVAL" "$LEASE_END_EPOCH"
python -B work/v167-training/postflight.py predict --base "$BASE" --incumbent "$V151" --candidate "$RUN/selected.pt" --out "$RUN/predictions.json" --receipt "$RUN/prediction-receipt.json" --device cuda
python -B work/v167-training/postflight.py grade --predictions "$RUN/predictions.json" --receipt "$RUN/prediction-receipt.json" --out "$RUN/grade.json"
```

在用户批准后创建 JSON 批准记录，字段为 `scope`（`shopfaq-v167-final-training`）、`user_approved`（`true`）、`config_sha256`（计划输出中的完整散列）和整数 `expires_at_epoch`。启动参数使用绝对路径。107 分配到期时间与批准到期时间取较早值。模型可否采用以固定盲测相对基线的表现为准。
