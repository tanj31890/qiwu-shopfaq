# ShopFAQ v141 上卡前准备

v140 继续作为当前成品。v141 提供同目标的候选适用性训练、单卡吞吐预检、断点续接和两个正常 HTTP 入口的模型对照。默认关闭模型。首轮正式验证用 `shadow`。经相同证据裁决和独立验收后才考虑 `nominate`。

## 数据与实验范围

已有作者用例分成训练 76 个、开发 27 个、内部留出 18 个子问。另备 54 个训练专用合成反事实，按 0.35 权重独立接入，可移除做消融。训练目标有支持、冲突、条件未定、当前资料不覆盖。只有逐条审定的候选标签参与损失。未审候选参与开发排序，排名第一记为未核。原开发集中多数子问仅审了一项。另附 dev-contrast 的 11 组、22 条话轮，每条都审核了同型号的竞争候选。近邻互斥关系以该对照子集和新会话回放分别计分。训练只读取显式提供的训练和开发文件。

另有 20 个对照组、40 条新编评估会话，三发布方、五款商品、四份原件在本轮拟合数据之外。会话尚未经过独立人审，原件在历史版本使用过。评估包由评估者独立保管。课程完整训练应继续按原件、家族、会话谱系审查并扩充真实话术，当前支持一轮探索性训练。JDDC 2.1 要由官方流程申请，淘宝 ECD 的原始标签用于回复匹配研究，均未作为本轮的商品原件监督导入。 [京东 JDDC 2.1](https://github.com/hrlinlp/jddc2.1#dataset-application) · [淘宝 ECD](https://aclanthology.org/C18-1317/)

依次比较 v140、BGE 冻结主干、BGE 局部 LoRA、去掉历史和合成数据的消融。BGE 底座为 `BAAI/bge-reranker-v2-m3`，发布方文档标注 568M 参数，现用快照 `953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e`。选保留已训模型，先看整体开发结果和错引。Qwen3-4B-Base 只有在独立数据和原件可达充分、错误集中在长历史时用同一候选目标对照。它比 BGE 大，两者的预训练与结构也有差异，报告按完整方案比较。首轮保留 BGE 作为更可部署的优先候选。 [BGE](https://huggingface.co/BAAI/bge-reranker-v2-m3) · [Qwen3-4B-Base](https://huggingface.co/Qwen/Qwen3-4B-Base) · [PEFT LoRA](https://huggingface.co/docs/peft/v0.15.0/package_reference/lora)

## 107 单 A100

将上一个 v140 本地运行包解压到项目路径，并将本包的 `work` 目录合并到该路径。训练代码依赖 Python 3.10+、已安装且适配本租期 CUDA 的 PyTorch 2.6 和本包 requirements.txt。使用该环境安装依赖，离线指向已下载模型快照。工作目录和 `--out` 指向该 107 用户的持久存储，先查看剩余空间和新租期截止时间。

```bash
python -m pip install -r work/v141-training/requirements.txt
export CUDA_VISIBLE_DEVICES=0
export HF_HUB_OFFLINE=1
nvidia-smi
# 例子中的模型路径由 107 当前实际快照位置提供
BGE=/actual/path/to/953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e
python work/v141-training/probe.py --base "$BGE" --data work/v141-data/train.jsonl --receipt probe-a100.json
```

取预检输出中的合格最快微批量。探测用训练集最长样本和真实反向传播，记录非填充 token 吞吐与实际显存。显存预算留给最坏样本和后续评估，优化目标为有效吞吐。分批运行冻结头和 LoRA，同时留出本地训练日志，避免两个训练进程争同一张卡。先以 `--stop-after 2` 验证首两步并通过 `--resume` 核验续跑，上一次三天的租期结束前预留校验与传输窗口。配置中的 `--minutes` 可按剩余操作预算设置，停止后保留续跑位置。再次申请同型卡时继续。

```bash
python work/v141-training/train.py --base "$BGE" \
  --train work/v141-data/train.jsonl --dev work/v141-data/dev.jsonl \
  --augmentation work/v141-data/train-synthetic.jsonl \
  --dev-contrast work/v141-data/dev-contrast.jsonl \
  --mode lora --batch 8 --accumulate 2 --epochs 3 --out runs/v141-bge-lora \
  --stop-after 2
# 以预检实测值替换示例 batch/accumulate，后续 resume 保持其余训练配置一致
python work/v141-training/train.py --base "$BGE" \
  --train work/v141-data/train.jsonl --dev work/v141-data/dev.jsonl \
  --augmentation work/v141-data/train-synthetic.jsonl \
  --dev-contrast work/v141-data/dev-contrast.jsonl \
  --mode lora --batch 8 --accumulate 2 --epochs 3 --out runs/v141-bge-lora \
  --resume
```

断点保留 `run.json`、`latest.pt`、`previous.pt` 和 `best.pt`。续跑核验底座文件、数据、训练代码、基础库及超参数；记录优化器、调度器、随机数、批次游标。回传时同时带上 `metrics.jsonl` 和预检结果。工具 `stage_qwen.py` 可从官方固定发布提交下载和校验大模型，并用 HTTP ranges 中断续传大分片。任何试验日志中的首两步都是工程联通性验证。

## 双入口验证

```bash
python work/v141-training/serve.py --base "$BGE" --checkpoint runs/v141-bge-lora/best.pt --port 8791
python work/v141-model-http/replay.py --suite smoke --out checks/v141-shadow \
  --model-mode shadow --model-rank-url http://127.0.0.1:8791/rank --model-timeout 30
```

同一正常 HTTP 流程下计有充分信息的首答、该追问时的动作、核证的值和出处、错误出证以及旧订单权限回归。给错字段仍可能从厂商真实原件读取无关信息，模型候选需接受原话和后端约束。课程效果须以冻结后的结果为准。



## 本地实测结论

真实 BGE 568M 的 LoRA 在最终数据上完成了 2 次 CPU 优化器更新，2,626,564 个可训练参数。所生成的检查点接入影子模式，网页和知识接口各 7/7 个请求正常，10 次真实候选打分成功。缩小的 XLM-R 和 Qwen 两种架构分别验证续跑与不中断得到逐位相同的 CPU 权重。Qwen3-4B-Base 已固定官方版本，保留本地部分预下载分片和恢复工具。完整 4B 底座、A100 BF16 吞吐和 CUDA 续跑均未验证。

将所有候选都设为支持的注入测试中，两个已开封面板的首答无新增。给定正确子问状态的旁路试验能恢复首答。首轮一个 A100 适合候选适用性和选项排序的探索实验，自动首答的训练还需要从原话验证型号、字段和条件的状态接口，并在隔离诊断中证明其能被现有裁决采纳。这个校验没有用真实订单或未开封的评估集。现有数据规模和人工复核范围以目录中的回执为准。

单独给出唯一正确候选的进一步实测也已通过诊断的完整回放。12 个漏答中，每端 9 个收到了正确候选，网页 6 个、知识接口 7 个进入真实证据重试，仍无新增首答。正式上卡若以自动首答为目标，应先证明带原话位置的型号、字段、有效条件能安全进入实际裁决。该验证和独立人审未完成时，当前包可保留为本地实验与探索性训练准备包。
