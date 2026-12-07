# 课程报告实验复现

本目录对应报告中的两个比较：在 461 道题上，四种方法选对字段的次数如何随题源和对话轮数变化；对其中 22 道长对话题，同一模型能从前文多找回哪些正确字段。前一项读取保存的预测，后一项实际运行模型。

## 目录结构

| 文件或子目录 | 作用 |
| --- | --- |
| `field-ranks.json`、`stratify.py`、`stratified-reference.json` | 依次为逐题排名、分层统计程序、按轮数和题源汇总的参考结果。 |
| `context-input.json`、`rescore_context.py`、`context-reference.json` | 依次为长对话题面与候选、两种输入条件的重评分程序、逐题字段顺序。 |
| `README.md` | 本页，说明目录内容、使用入口与示例。 |

本页操作入口　[复算逐题排名](#461-题对话轮数分层与逐题源剔除)　·　[改变对话输入](#22-题长对话前文消融)　·　[重建排序参数](#a100-训练与断点恢复)

### 从题面找到同一道题的两次预测

在仓库根目录运行下面的 Python 片段，只需标准库。题面与预测通过 `id` 对齐，因此两个文件的记录顺序可以不同。

```python
from pathlib import Path
import json

folder = Path("训练与实验/课程报告复现")
items = json.loads((folder / "context-input.json").read_bytes())["rows"]
results = json.loads((folder / "context-reference.json").read_bytes())
item = next(row for row in items if row["gold"] == "两卡扣中点距")
result = next(row for row in results if row["id"] == item["id"])
print(result["turns"], result["current"][0], result["full"][0])
```

输出为 `8 伸出墙面长度 两卡扣中点距`，依次表示轮数、只读末句的首位字段、加入前文的首位字段。

## 输入文件与运行环境

若要解释长对话结果，可先用 `stratify.py` 从 `field-ranks.json` 得到轮数与题源分层统计，再用 `rescore_context.py` 对 `context-input.json` 中的同一批问题改变上下文，得到两种输入下的逐题排名。前一项比较模型，后一项固定模型并改变输入。

以下命令均在仓库根目录执行。商城和 CPU 模型推理使用 `商城系统/requirements-model.txt`，A100 排序训练使用 `requirements-training.txt`。训练指南记录训练设置和数据划分。

## 启动商城并查看资料出处

```sh
python -m pip install -r 商城系统/requirements-model.txt
python prepare_models.py
python 商城系统/start.py --demo-login
```

准备脚本按固定修订下载公开基座和中文编码器，可复用已经下载的权重。在浏览器打开 http://127.0.0.1:8761/，选择“顾客一”，从“我的订单与售后”打开订单，选中商品并提问。可以核对答复所指的商品、使用的字段和资料出处。

## 保存预测的排序复算与对话意图重训

```sh
python reproduce.py ranking
python reproduce.py dialogue
```

- `ranking` 从目标排序题组读取 `cuda-decisions.json`、`public.json`、`labels.json`，计算两种训练设置的字段命中与证据选择，生成 `runs/ranking-comparison.json`。
- `dialogue` 冻结中文 BGE 编码器，根据带标注问法与起始参数重拟合五类意图分类头，将参数写入 `runs/dialogue-intent.json`，并与商城参数逐字节比较。先准备模型并安装商城依赖。

两个入口均排他创建输出。复跑可使用 `--out runs/ranking-repeat.json` 或其他尚未使用的路径。

## A100 训练与断点恢复

在配备单张 A100 80 GB 的 Linux 环境中执行，示例路径需替换成实际持久目录。

```sh
python -m pip install -r requirements-training.txt
python prepare_models.py
python reproduce.py train --out /path/to/persistent/ranker
```

训练从课程起始 LoRA 适配器继续，适配器和数据路径由 `reproduce.py` 指定。`selected.pt` 是开发集选中的推理参数，`training.json` 记录训练步数、开发表现、吞吐和显存。`latest.pt` 等检查点保存模型、优化器、随机状态和数据位置。恢复时使用相同的环境、参数和输出目录，并追加 `--resume`。如需从公开基座初始化，使用单独输出目录并添加 `--from-base`。恢复该次训练时保留该参数。

CPU 短程恢复可执行 `python reproduce.py resume-demo`。该入口构造小模型和四组样本，从第 2 步中断并继续到第 4 步，与连续训练权重逐张量比较，完成后清理临时文件。

## 461 题对话轮数分层与逐题源剔除

```sh
python "训练与实验/课程报告复现/stratify.py" --out stratified-local.json
```

`field-ranks.json` 保存逐题名次，`stratified-reference.json` 保存参考汇总。运行后先看 `pooled.hits`，四种方法应依次命中 384、353、370、406 题；再看 `turns` 按轮数分组，或看 `leave_one_source_out` 比较剔除某一题源后的结果。每行提供题号、题源、轮数和四个模型设置下金标准字段的名次。按单轮、两轮、三轮和四轮及以上统计首位命中。逐题源剔除依次去掉一个题源，在其余题上重算部署模型相对冻结排序器的首位命中变化。九次变化介于 6.38 和 8.82 个百分点。

面板来自课程自编的带证据题组，包含已有标定题和回归用例。原始排序合并时要求金标准字段有证据、候选字段不少于两个且具备候选角色，排除源内训练子集、重复末轮问句和字段标签组，以及与训练问句或训练目标重复或近似的末轮问句。近似判定适用于规范化后至少 10 字的问句，使用长度比 0.88、字符二元组重合比例 0.72 和 `SequenceMatcher` 相似度 0.92。四种设置共享同一题目和候选字段文本。这里复算固定面板的预测统计，题源切分用于检查敏感性。

## 22 题长对话前文消融

准备商城依赖和模型后，在本地 CPU 重新推理。

```sh
python "训练与实验/课程报告复现/rescore_context.py" --out context-local.json
```

`context-input.json` 为同一面板的全部 22 道四轮及以上题，包括完整查询、候选字段文本、金标准及完整输入的参考字段顺序。脚本校验部署适配器和公开基座，在 256 token 上限下用同一交叉编码器和适配器分别评分。两次输入共享候选字段，一次使用完整查询，另一次从前文标记处截去前文（含近期来话）。`context-reference.json` 保存两种设置的逐题字段顺序。每条记录的 `gold` 是正确字段，`current` 是仅使用本轮问句的排名，`full` 是加入前文的排名；将每份排名的第一项与 `gold` 比较即可判断命中。完整输入有 17/22 道首位命中，只保留当前子问有 14/22 道，完整输入使 6 道由错转对、3 道由对转错。

## 报告图表与商城交互

图表索引列出八幅报告插图、逐题数据、模型推理入口和绘图命令。商城的交互回放使用独立的本机订单库。在仓库根目录启动测试商城：

```sh
python 商城系统/start.py --demo-login --port 18849 --state-dir runs/browser-store
```

另开 PowerShell，使用同一 Python 环境。手机窗口用例切换三种屏幕宽度，并从窗口内登录、查看订单和返回桌面布局。报价用例覆盖数量追问、库存和规格切换。售后用例创建订单、办理退货并核对两端状态。每次完整回放可使用一个新的状态目录，以下两处状态目录须相同。

```powershell
python -m pip install playwright==1.57.0
python -m playwright install chromium firefox webkit
python 商城系统/checks/mobile-preview.py http://127.0.0.1:18849
python 商城系统/checks/quote-mobile.py http://127.0.0.1:18849
$keyFile = python 商城系统/start.py --demo-login --state-dir runs/browser-store --operator-key-path
python 商城系统/checks/account-admin-workflow.py http://127.0.0.1:18849 --key-file $keyFile
```

## 怎样解释一条因前文而改变的排名

在 `context-reference.json` 中搜索“两卡扣中点距”。这道八轮问题只看当前问句时，“伸出墙面长度”排第一，卡扣间距排第二；加入前文后，卡扣间距升到首位。在汇总里，这道题贡献一次错转对。两次推理使用同一批字段，所以变化可以归到上下文条件。

## 用两份输出回答不同的问题

`stratify.py` 的 `pooled` 与 `turns` 统计四种方法在同一题组的首位命中；`rescore_context.py` 的 `current` 与 `full` 在同一模型上改变前文。前者用来比较方法，后者用来解释输入发生变化后是哪一道题改变了判断。

上一级：[如何从训练材料读到报告结论](../README.md)。
