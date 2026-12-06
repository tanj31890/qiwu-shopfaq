# v143 商品状态与订单边界审查

## 留出材料

10 个成对行为测试、20 段本轮审查代理新拟的中文口语对话、22 个子问。15 个子问可从文件直接回答，7 个需要正确处理边界，其中型号未定 1、测量对象已撤回 1、手持实物缺证 2、匿名订单 3。对照包含同字段换货号、两款数值相同仍须引用当前款、改口后旧条件失效、VESA 与口语同义、两子问交换次序。

这批对话没有真实客户或独立人工作者。五个 SKU 都属 Ergotron LX 家族，来自同一份前代已经安装过的规格表，可检验新表述下的跨训练来源表现。它不支持跨厂商、真实交易或线上流量的结论。作法采用 CheckList 的行为对照思路。[CheckList 原论文](https://aclanthology.org/2020.acl-main.442/)

重新下载 PDF 后核对第 2 页的 Part #、Includes、Lift、Weight Capacity、VESA；附件的否定指该货号原厂清单未列。原件 3,822,813 字节，SHA-256 为 `af28388406c55e72ba90d9142f04b183426e43559e403a924a36812310416658`，与既有来源档案一致。口语“四个孔中心到中心”在本轮新对话中出现，其措辞没有被确认为全网首次出现。[Ergotron 厂商原件](https://media.ergotron.com/reserved/resources/lx-arms-fur-all-ea-orig.pdf)

`cases.json` 在首次 HTTP 请求之前冻结，SHA-256 为 `87d624b7514399dfb20b757130fd72e1299b488b00716a5386a7d7e5e8e43816`。冻结器扫描 13 份 v141、v142、v143 训练、开发及既有留出文件的原件标识、URL、SKU、品牌和完整末问，均无命中。具体输入 SHA 在 `freeze.json`。此检查只覆盖列出的项目文件，不能审计基础模型预训练语料或证明语言从未出现。训练和实现人员只收到依赖缺失的调用栈，报告出的新面板行为仍需在另一份留出上才能构成下一轮盲测。

## 两个 HTTP 入口

评分仅向业务接口提交买家原话。客户端独立检查分问数量及顺序、公开答案唯一引用、对应型号与字段下的结构化值/单位、买家可见答案中的值、证据页当前版本 200 和错误版本 404、原件 SHA、URL、定位与证据正文。边界子问检查动作、所有命名空间的零引用、缺槽与具体提示。一个对照要求两臂各自所有子问同时通过。证据文本使用中文、数字和单位的有限同义词表；不同表达应保留原文复核。

下表记录两个归档程序首轮的本地匿名 HTTP 回放。每行是一个版本、一个入口的独立分母。四行结果一致。使用 verified/catalogue 模式，未在本次测量中加载神经网络。

| 版本及入口 | HTTP 200 | 完整会话 | 两臂全对 | 公开值和来源均对 | 对症处理边界 | 错引会话 |
|---|---:|---:|---:|---:|---:|---:|
| v142 Chat | 12/20 | 2/20 | 0/10 | 1/15 | 1/7 | 0 |
| v142 Knowledge | 12/20 | 2/20 | 0/10 | 1/15 | 1/7 | 0 |
| v143 首版 Chat | 12/20 | 2/20 | 0/10 | 1/15 | 1/7 | 0 |
| v143 首版 Knowledge | 12/20 | 2/20 | 0/10 | 1/15 | 1/7 | 0 |

各入口 8 次断连时，服务端日志均显示归档未包含 `v6_public/catalogue/registry-manufacturer.json`。先修完整发布依赖，同时保留失败分母。其余请求包含对明确 SKU 重复问型号、现场缺证时只给通用提示等行为。所有错误都保存在原始回执，零错引与多次断连同时成立。

登记表修复后，用同一冻结面板和经修词后的同一评分器重复运行两次。40 份逐问回执文件完全相同，SHA-256 为 `7095e0e5f8e9cd61235d8e9bb1a36f84a679988492c4dee6028ddaa85a119e3f`。第二遍各 Python 文件在开始和结束的哈希保持一致。两入口分别 HTTP 200 达 20/20，22 个子问全部结构对齐，公开答案 6/15，完整会话 7/20，完整对照 2/10。边界只通过型号不定 1/1，撤回属性 0/1、实物 0/2、订单 0/3。错引和越界直接作答均为 0。该结果已经使用首次开启后的面板，应作回归对比。最终回执在 `checks-final/confirmed/summary.json`。

旧评分器会在应确认订单时给“请先确认具体商品”计分。新评分器按真实意图判分。首轮人工式审阅发现一个修词问题，在真正需要确认型号的臂上，“请先确认具体商品”与 `product_id` 足以确认型号。对两个入口的同一批原始回执应用相同规则；同时将传输失败的空答复按零项处理。初始 `summary.json` 和回执均保留，本文使用 `replay-v142/adjudicated.json` 与 `replay-v143/adjudicated.json`。最早的两个 `results-*` 目录记录未加捕获时因断连中止的运行，不计入分母。

## v142 的两处可证实测量问题

1. **答错澄清对象仍可得分。** 已有三品牌案例 `v133-delonghi-list-vs-parcel/1` 的 Knowledge 回答把一个订单子问拆成两段并两次要求确认具体商品。原标注指定 `order_id` 或 `authorization`。旧 `replay.run` 按位置检查 `clarify` 与缺少 PUBLIC/ 引用，给第一段计正确。新增评分同时核对子问结构、追问目标、可见答案值与全部引用。真实旧回执的复查见 `v142-measurement.json`。
2. **checkpoint 选择、指标与出包对象错位。** v142 paired 三个 epoch 的 68 条开发候选均被判断为 support，macro-F1 均为 0.182243；可见的 owner 精确起止从 0 到 18 再到 32（分母 37）。开发和旧测试的 field 与 condition 都有 0 个监督坐标。训练使用严格大于 macro-F1，选到 step 14。末轮 heldout 先载入 step 14，却把循环当前步 42 写入回执。打包的 `portable.pt` 标明 step 42；证据分类头和三种指针的实测张量都与 latest 的对应权重相同，均与 best 不同。应使用有标注的开发对照选模，分别记录实际评估和实际导出的文件 SHA 与 step。这项对照并未估计纠正后会提升多少。

## 复现

在工作区根目录运行，输出目录须为新目录。

```powershell
python -B -X utf8 work/v143-state-audit/freeze.py PATH_TO_THE_MANUFACTURER_PDF
python -B -X utf8 work/v143-state-audit/evaluate.py --release v143-state-http --out work/v143-state-audit/new-run
python -B -X utf8 work/v143-state-audit/rescore.py work/v143-state-audit/new-run
$env:PYTHONPATH = (Resolve-Path 'work/v141-training/local-deps').Path
python -B -X utf8 work/v143-state-audit/diagnose_old.py
```

也可传 `--origin http://127.0.0.1:PORT` 测已启动的候选。此时服务的实际构建和提供方需随外部运行单独记录，评估进程只能观察 HTTP 返回。
