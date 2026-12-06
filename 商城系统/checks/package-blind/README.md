# 包装问答独立盲测

18 题共三组，每组 6 题。包装数量要求答对所选商品行、资料字段、数量和单位。成交资料未列明随附物品时，必须提到顾客所问的物品并说明资料缺失。对照题核对已购数量或售后查询入口。所有题只计首次回答，使用两个示例顾客的账号。此题集用于验收，模型和规则开发完成后再揭示逐题回执。

题集 SHA256 为 `cc540158545fb4f1bd233ddcbfd25e52b0eacd1b3589e31fcb0ff478118f67b4`。上版基线来自已发布运行包的独立实例。`baseline.json` 保留逐题原始响应，打开会看到题目。

在附件目录运行以下命令。将端口改为使用 `--demo-login` 和独立状态目录启动的候选实例端口，等待模型就绪后执行。

```powershell
python -B -X utf8 evaluate.py http://127.0.0.1:8903 --output candidate.json
python -B -X utf8 evaluate.py --compare baseline.json candidate.json --output comparison.json
```

首条命令在终端只输出汇总。对照命令会检查题集、问题顺序、成交快照和评测附件文件指纹。`comparison.json` 包含逐题回执。
