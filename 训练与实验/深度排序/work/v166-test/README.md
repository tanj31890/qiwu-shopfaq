# ShopFAQ v166 零售组合证据评测

五个虚构商品家族，16 段中文购买对话，每段两项待答，共 32 项。24 项应答、6 项缺证、2 项冲突。按场景分别给出完整通过和逐项通过，证据不足的一项不影响同轮其他可答项。该面板用于评测未来支持组合问答的入口，当前单字段菜单和本次 v166 运行候选未用这组数据进行推理。

| 家族 | 用例数 | 同轮问题和易错条件 |
| --- | ---: | --- |
| 玖岚布景配件 | 3 | 核对横杆和滑扣两个配合条件并计算两盒数量。顾客改款后保留横杆，旧款和撤下原件不能替代。 |
| 栖墨道摆拍托架 | 3 | 换成同一单位后判两份原件是否一致，同时计算四套件数。加入矛盾原件、错工况及缺第二来源。 |
| 渔谷川陈列罩 | 4 | 比较高矮两款的展开尺寸并按格子净高判断。对照折叠、撤回替换、两份现行原件冲突。 |
| 汾络可布艺烘整笼 | 3 | 计算盒、袋、片三级数量，再按固定座版本决定能装满几台。版本不明时仍须回答件数。 |
| 麦岫廓橱窗轨盘 | 3 | 托盘改款后同时核对净深和接口，测量状态一致才能给出组装判断。 |

## 回放和评分

从仓库根目录执行，使用全新的输出路径。第一步由持有题册的评测员执行。推理端只接收 `cases.json`。`scenarios.py` 与 `labels.json` 含参考答案，调用待测入口时不要一起分发。候选系统生成满足下述结构的 `predictions.json` 后，先封存原文件，再交给评分端。

```powershell
py -3.14 -B -X utf8 work/v166-test/benchmark.py export checks/public/cases.json checks/private/labels.json
py -3.14 -B -X utf8 work/v166-test/benchmark.py seal checks/public/cases.json checks/predictions.json checks/seal.json
py -3.14 -B -X utf8 work/v166-test/benchmark.py grade checks/public/cases.json checks/private/labels.json checks/predictions.json checks/seal.json checks/report.json
py -3.14 -B -X utf8 work/v166-test/self_check.py
```

公开 JSON 提供不含标签语义的案例 ID、按时间排序的顾客消息、待答项及当前可见资料。已撤或被替换的资料明确带状态。推理端的 JSON 对象只有 `cases` 数组。每项含 `id` 和 `claims`，每个 claim 含 `key`、`status`、`value`、`citations`。

- `answered` 的值用整数或 JSON 布尔值。长度统一用毫米，其他整数的量纲由待答项给定。引用包括推导所需的全部原件。
- `missing` 和 `conflict` 的值为 `null`。冲突需引两份冲突原件，缺证时按题目允许引仍然适用的部分证据。
- 引用用资料 ID 列表，顺序任意。错误原件、过时原件、未报项和对缺证或冲突项给确定值分别扣分。整段两个待答项均通过才算整段通过。

题册和评分器由同一作者建立。参考输出 16/16 场景、32/32 待答项只用于评分器自检；9 种有意错判全被拒绝。修改预测一个字节会被拒绝，两次导出逐字节一致。扫描 v165、v166 的 `train.jsonl`、`dev.jsonl` 及 `cards.json`，五组家族名称和十一型号字面量均未命中。未访问既有留出集或其标签，未用模型或 GPU。
