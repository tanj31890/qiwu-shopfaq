# 售后问题范围识别

本包提供独立训练、校准和盲测语料、续训起点、源程序及参考实验报告。`environment.json` 记录参考 CPU 环境。`encoder.json` 固定基座的提交和文件摘要。

在仓库根目录运行 `python prepare_models.py` 后，进入本目录。在已安装参考依赖的 Python 3.12 环境运行 `python -B after_scope_reproduce.py run --encoder 本地中文BGE目录`。程序先校验全部输入，再离线续训并重跑 160 条盲测。基座目录须包含 `encoder.json` 列出的文件。

结果写入 实验工作目录的 `after-scope-report.json`，并用 `reproduction-result.json` 报告指标和权重摘要的对比。参考指标有差异时程序返回失败；不同平台产生的权重逐字节差异单独列出。用户数据均为模拟话术，不需要店铺账号。
