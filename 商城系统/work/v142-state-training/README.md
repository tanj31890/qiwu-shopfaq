# ShopFAQ v142 多轮状态与训练扩充

本轮把状态提议和原件回读接到网页及知识接口。提议包括商品、字段、用户原话位置及适用条件。后端独立核验这些信息，已有证据答案优先，能够唯一核验的提议才可补答。公开资料与本人订单隔离，默认关闭实验提议源。可选目录规则基线与模型服务共用核验器。目录规则不读取评估标签。参考 SOM-DST 的状态更新、TripPy 的原话指针和 HFL 的中文编码器。 [SOM-DST](https://aclanthology.org/2020.acl-main.53/) · [TripPy](https://aclanthology.org/2020.sigdial-1.4/) · [HFL RBT3](https://huggingface.co/hfl/rbt3)

## 训练数据和实际使用范围

- CrossWOZ 按官方切分转为 42,346 个训练用户轮、4,229 个开发用户轮、4,238 个测试用户轮。公开数据由人类角色扮演收集。快照差量用于通用状态操作监督，clear 表示下一轮状态中槽消失，尚不能等同于买家主动明确撤回。模型输入只见截至当前的对话和槽位名称。先用其中 1,200 个操作样本做 CPU 迁移试验，测试 300 个独立操作样本。 [CrossWOZ 官方论文](https://aclanthology.org/2020.tacl-1.19/) · [官方固定版本](https://github.com/thu-coai/CrossWOZ/tree/df82c9fdff91b9b130f2d6b89110d3870ba6260e)
- 新核对 Arduino 和 Raspberry Pi 的 7 份正式原件，加入 6 家族、16 个型号、74 段合成商品对照。原件与对话分别存放，答值只进归档审计。新合成采样和上一版 54 段合成按 0.4 权重，与原 76 条作者用例联合。最终训练 319 个已审候选判断，其中支持 116、冲突 77、未知 95、缺证 31。旧有家族分组仍隔离。新增厂商训练事实不作为现有店铺商品自动安装。
- ECD 论文确认为匿名化真实淘宝客服会话，原标签用于回复检索。官方完整发布链接要求登录，数据许可未核实。JDDC 2.1 要官方授权申请。此轮两者均未并入训练。 [淘宝 ECD](https://aclanthology.org/C18-1317/) · [JDDC 2.1](https://github.com/hrlinlp/jddc2.1#dataset-application)

## 复现

先在同一套干净目录中叠加 v140 本地成品、v141 上卡准备、v141 独立评估和本包。已有 Python 环境使用 v141 的依赖版本和匹配本机 CUDA 的 PyTorch 2.6。以项目根为工作目录，下载官方固定版 RBT3。已有 `rbt3` 完整目录可直接复用。

```bash
python work/v142-state-training/stage.py work/v142-state-training/rbt3
python work/v142-state-training/fit.py --base work/v142-state-training/rbt3 \
  --train work/v142-domain-data/crosswoz-train.jsonl \
  --dev work/v142-domain-data/crosswoz-dev.jsonl --test work/v142-domain-data/crosswoz-test.jsonl \
  --out work/v142-state-training/operation-r1 --train-limit 1200 --dev-limit 180 --test-limit 300 \
  --length 160 --batch 24 --epochs 1
```

使用相同监督和预算对比官方 RBT3 初始化与通用监督初始化。迁移臂比下方基线只多 `--init-from work/v142-state-training/operation-r1/best.pt`，输出目录改为 `product-transfer`。评估集从不进入梯度。`--resume` 检查权重、输入、代码与精度并恢复优化器、随机数及批次位置。当前 CPU 结果适用于开发和结构测试。

```bash
python work/v142-state-training/fit.py --task evidence --base work/v142-state-training/rbt3 \
  --train work/v141-data/train.jsonl --train-spans work/v141-data/train-spans.jsonl \
  --augment-train work/v142-state-training/product-augmentation.jsonl \
  --augment-spans work/v142-product-data/train-spans.jsonl \
  --dev work/v142-state-training/product-dev.jsonl --dev-spans work/v141-data/dev-spans.jsonl \
  --test work/v141-data/test.jsonl --test-spans work/v141-data/test-spans.jsonl \
  --length 160 --batch 24 --epochs 2 --threads 2 --lr 0.00012 \
  --out work/v142-state-training/product-base
```

验证目录提议和真实模型，输出目录必须是尚未创建的路径。模型服务只绑定本机，且需给出置信度和差距足够的唯一提议。商品按原话指针核验，未确认型号、不同语义字段、合同缺证及私人订单会回退。当前验证器只在已有明确字段依据的受限场景补答。

```bash
python work/v142-state-http/verify.py --suite independent --mode verified --out checks/v142-catalogue
python work/v142-state-training/check_model.py --out checks/v142-fitted
```

## 已实测

- 目录提议器在原三品牌面板两端分别为 15/25，原 v140 首答为 13/25，均无错引。在 40 条新编话术上两端依然各 4/20 个可答子问。34 个原有业务用例通过，独立控制记录还验证了近期字段指代及工况保留、错误/遗漏条件和私有订单隔离。
- 通用模型的 300 条操作对照用完整历史得到 macro F1 0.537，移除历史为 0.264。21 条 clear 的正确数为 0。已有 CrossWOZ 训练、开发、测试切分保持不变，这些成绩属于外部模拟任务。
- 商品状态任务比较了同预算的基础 RBT3 和 CrossWOZ 迁移 RBT3。设备领域以外的 16 个已审内部留出候选均为 macro F1 0.204。第三臂启用 `--paired`，使用最终更正过的原话选择证据，跑三轮。模型在开发集可见的 37 个型号锚点中定位 32 个，但四分类仍退化为全部支持。在 22 个同问错项中，将正确候选排第一的数量依次为 9、7、8。相同开发对照的官方 BGE 568M 零样本为 16/22。两种编码器和目标不同，所测差距只支持选择下一阶段的候选排序基线。
- 第三臂在本机真实状态端点的 48 个产品 HTTP 请求中，触发 27 次模型请求，全部弃答。两端保持 13/25，未新增自动首答。实际成品保留已核验的目录状态方案。商品模型、真实客户语料和更广的独立人审未达到放行标准，当前工作未消耗 A100。
