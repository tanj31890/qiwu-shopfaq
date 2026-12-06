# 商品对比中的字段排序

在「商品对比」里选择商品和工况，描述想查的规格。服务将该范围现行资料中的字段名列成按钮。点选任意按钮后，原有商品对比服务按所选范围核对现行资料和冲突。

## 离线运行

用含 PyTorch 与 Transformers 的 Python 启动课程包。将 `SHOPFAQ_FIELD_BGE_BASE` 设为离线 BAAI/bge-reranker-v2-m3 快照目录的绝对路径，其中六个文件应匹配本目录的 `bge.json`。版本为 `953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e`。模型参数约 2.27 GB，由操作人提供。首次需要排序时，服务验证文件并在 CPU 加载模型。默认模式、资料不支持、用户要求只列选项，或本次服务进程加载失败时，返回完整字段目录。更正模型配置后重启即可。复验环境为 PyTorch 2.6.0+cpu、Transformers 4.51.3、PEFT 0.15.2。冻结基座模式仅需前两项及其依赖。

公开开发回放有 8 种模拟商品、23 段问题。冻结基座将正确字段排在第一位 21 次，按问题与字段名的共有字符数排序为 16 次，固定目录为 8 次。两处首位错误分别是将整椅前后深度排成座面前宽，以及将单袋滤芯支数排成每盒袋数。复核全部 73 个按钮返回 71 个有出处的值和 2 次资料冲突。此处测的是既有商品菜单，适配器成绩待独立终训验收。

在「终训与验收」解包根目录复验，将 `RUNTIME_ROOT` 指向「课程运行版」解包根目录。第二行通过本地真实 HTTP 使用字段排序，随后分别点击有据字段、资料冲突字段、模型排序靠后的正确字段。此次实测首个 CPU 请求用时 16.27 秒，随后两个请求用时 1.09 秒、2.42 秒。

```sh
python -B work/v169-model/check_fields.py --base "$BASE" --out frozen-check.json
python -B work/v169-model/check_http.py --release "$RUNTIME_ROOT" --base "$BASE" --out http-check.json
python -B work/v169-model/check_release.py --out release-check.json
```

## 已验收适配器的发行

正式候选仍须完成 v169 训练。运行目录应包含 `selected.pt`、`completion.json`、`predictions.json`、`prediction-receipt.json`、`grade.json` 及已提交训练检查点。成绩与来源均由正式评分、训练核验入口重新验证。发行器还使用本页 23 问对照同一基座与候选，每类商品的首位正确数都须保留，且当前冻结基座至少复现 21 个正确首位。

在**终训与验收包**中，用第一行查看发行范围和文件散列。它输出 `approved: false`。操作人另行批准这个字段排序范围后，提供含相同散列且 `approved` 为布尔值 `true` 的 JSON 文件。发行器只接收 `shopfaq-v169-compare-field-order` 范围。训练批准和字段排序发行批准分开留档。

```sh
python -B work/v169-model/promote.py inputs --run "$RUN"
python -B work/v169-model/promote.py issue --run "$RUN" --base "$BASE" --incumbent "$V151" --approval "$FIELD_APPROVAL" --out "$NEW_RELEASE_DIR"
```

成功后，将同一输出目录中的 `manifest.json` 和 `selected.pt` 一并交给运行机。继续配置正确的基座目录，并设置以下两个环境变量，再启动课程包。正式适配器运行需要 PEFT。

| 环境变量 | 内容 |
| --- | --- |
| `SHOPFAQ_FIELD_MANIFEST` | 已发行的 `manifest.json` 绝对路径 |
| `SHOPFAQ_FIELD_MANIFEST_SHA256` | 发行器给出的清单 SHA-256，从已批准发行结果单独核对 |

运行时核对清单、模型/代码散列及 LoRA 全部张量名称、类型、维度和有限值。清单配置缺项或失配时回到普通目录。小型 BERT 的 CPU 测试实际优化一次、加载 LoRA、并逐位复现导出前的输出。它还验证错误的批准或评分、清单或散列、张量集均会被拒。实际课程适配器的训练、冻结盲测与发行仍待完成。
