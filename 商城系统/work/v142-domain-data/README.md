# v142 中文多轮状态辅助监督

CrossWOZ 官方固定提交 df82c9fdff91b9b130f2d6b89110d3870ba6260e，Apache-2.0。资料为人类双人角色扮演的 Wizard-of-Oz 模拟任务对话，覆盖酒店、餐馆、景点、地铁及出租车。官方列出的现有对话保持原分桶。

| 文件 | 上游会话 | 用户轮 | 状态变化轮 | 槽位覆盖 |
|---|---:|---:|---:|---:|
| crosswoz-train.jsonl | 5,012 | 42,346 | 22,777 | 26 |
| crosswoz-dev.jsonl | 500 | 4,229 | 2,287 | 26 |
| crosswoz-test.jsonl | 500 | 4,238 | 2,272 | 26 |

每行是 crosswoz_state 任务。turns 含截止当前用户轮的完整自然语言历史，assistant 表示之前的上游系统角色。turn_index 为原会话从 0 开始的发言索引。state 是随后系统轮所附的第一轮数据库查询约束 sys_state_init，忽略空值和 selectedResults。模型输入仅使用 turns，state 和 updates 是监督。updates 列出相对前一个用户轮快照的 set 和 clear，训练侧 33,175 次新增、4,037 次替换、5,664 次清空。clear 表示原标注下一快照已无对应条件；它本身不证明用户原话做了撤回。保留未变轮以避免将任何新输入均学成改状态。构建时逐轮回放差量以验证原状态，检查完整会话标识和规范化完整对话跨分桶无交集。

本任务独立于 v141 商品证据和客服动作监督。分开报告 CrossWOZ 状态准确率、变化操作准确率和 ShopFAQ 自然首答指标。复现命令为 python -B work/v142-domain-data/build_crosswoz.py。上游原 ZIP 和 Apache 许可在 raw，crosswoz-receipt.json 保存输入输出哈希及逐分桶计数。

- CrossWOZ 官方数据格式：https://github.com/thu-coai/CrossWOZ/blob/df82c9fdff91b9b130f2d6b89110d3870ba6260e/README.md
- 论文：https://aclanthology.org/2020.tacl-1.19/
- 许可：https://github.com/thu-coai/CrossWOZ/blob/df82c9fdff91b9b130f2d6b89110d3870ba6260e/LICENSE

## ECD 核查

ECD 论文作者报告，资料源于匿名化的淘宝合作商户买家与客服对话，上游任务是给定上下文选择回复。训练、开发、测试规模分别约 100 万、1 万、1 万个上下文与候选回复组合，含检索生成的负例。可用作单独的回复排序任务，缺少本项目的原件引文和状态金标。官方代码仓库固定提交 f2e15d6600ccda0db32eee98b2ca67c322071964 带样本，根目录没有许可证文件。作者链接的完整语料 Google Drive 打开后显示登录入口，直下载连接超时。本轮未取得完整数据或独立的许可条款，未导入任何 ECD 条目。

- ECD 官方发布：https://github.com/cooelf/DeepUtteranceAggregation/blob/f2e15d6600ccda0db32eee98b2ca67c322071964/README.md
- ECD 论文：https://aclanthology.org/C18-1317/
