# 商品规格语料与验证

全部商品、规格、对话和顾客需求均为模拟。每个家族分别设计两个有独立名称的商品，同家族的两个商品有同名的两款，每款登记三项属性。问题涉及商品改选、前后指代、单位转换、含等号的上限比较、未选款式及资料缺项。正例均可定位到一条具体版本的规格卡。

| 数据 | 家族 / 商品 / 款式实例 | 规格卡 | 对话 | 可回答的重排组 | 另行逐题编写的对话 |
|---|---:|---:|---:|---:|---:|
| train | 14 / 28 / 56 | 168 | 522 | 405 | 18 |
| dev | 5 / 10 / 20 | 60 | 204 | 159 | 24 |
| cold | 5 / 10 / 20 | 60 | 180 | 封存 | — |

**输入与标签。** 每个分区的 docs.jsonl 是独立规格注册表。每条含 doc_id、family、product_id、product_name、variant、field、field_name、value、unit 和原始 text。cases.jsonl 分开存 history、query、candidate_ids 及 gold。以 history 和 query 作为顾客输入。candidate_ids 是公开文档的无标签候选列表，已为每题打散，全部十二条来自同一商品家族。字段值及单位按原文保留；材质没有单位。action 为 fact、check_limit、clarify_product、clarify_variant 或 unknown_field。gold.answer_value 在上限判断时为布尔值，true 表示需求在上限内。request_value 及 request_unit 记录顾客的实际用量，request_normalized 以该字段的登记单位表示。同家族、同场景的派生题在同一分区。

**训练入口。** train/sft.jsonl 包含 522 条对话，assistant 最后一轮给出结构化动作、商品、款式、字段、证据与答案。当前仅提供 SFT 语料。train/rank.jsonl 和 dev/rank.jsonl 可直接交给随包 train.py。该重排器以顾客对话和十二条同家族原文为输入，并在 405/159 组上选取引用；缺资料及需澄清的题未进入这个排名任务。另有 bge_field_shadow.py 可导出针对已绑定具体 SKU 的字段组，显式处理无资料候选。其作用范围和分母与全家族排名不同。

**开发质检。** audit.py 逐题核对规格原文、同商品错款、同款错商品与同 SKU 错属性三种负例，检查 unit 换算、边界、训练导出和 20 项目录变更。输出 qa.json。匹配商品、款式和数值占位后，train/dev 末问分别有 150/117 种，精确重合为 0。各分区有独立的核心字段问法和外围模板，训练与开发仍共享中文词汇及意图。多数对话来自交叉生成，题数超过独立语言样本数。冷启动仅核验字节指纹及清单中的家族隔离，同包发布时须由评测流程控制何时解封。

**独立复核。** review_probes.json 是开发完成后另写的 16 条定向找错问法，覆盖整件和部件、外部与适配宽度、计时时长与响铃、只知部分载荷、多问和上下文。review_http.py 将它们作为普通顾客请求发送给本地 HTTP 服务；首跑留在 review_http_first.json，记录当时的服务代码、模型和题组指纹，及逐条的面客答复。复用这些问题修复后，应另存回归结果。16 条为针对性检查，本地服务默认使用模拟商品和账号。

**复现步骤。** 在 shopfaq 包根运行以下命令。第二行可在临时目录重建全部数据，比较 manifest.json 中各分区的 SHA-256 即可。

~~~shell
python v5_corpus/audit.py
python v5_corpus/build.py --out ../v5-rebuild
python train.py --train v5_corpus/train/rank.jsonl --dev v5_corpus/dev/rank.jsonl --run-root ../v5-tiny --device cpu --tiny --epochs 1 --batch-size 32 --microbatch 4 --max-length 120 --cpu-threads 2 --eval-every 13 --save-every 13
python v5_corpus/dev_rank.py --snapshot /local/path/to/bge-snapshot --threads 6 --output ../v5-dev-base-rank.json
python v5_corpus/review_http.py --output ../v5-probe-rerun.json
~~~

构建与数据审计只依赖 Python 标准库。全量 CPU tiny 训练记录在 tiny_smoke.json，Python 3.12.14、torch 2.8.0+cpu，405 个查询组完成 13 步参数更新，159 个开发组上最佳步数为 0。它验证了训练文件、优化和导出能够衔接。dev_rank.py 使用本地已有的 BAAI/bge-reranker-v2-m3 权重，离线 CPU 打分。核对固定版本 953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e。全家族参考实验只读 dev，逐题结果存于 dev_bge.json。
