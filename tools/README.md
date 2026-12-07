# 工具

仓库的模块路径配置。准备模型、启动商城及运行复现实验时会自动读取。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `module-layout.json` | 定义发布目录与程序读取路径的对应关系，由 prepare_layout.py 读取。 |

## 配置与使用

从仓库根目录运行 `python prepare_layout.py`。该步骤仅使用 Python 标准库，启动脚本也会自动执行；准备好目录后再运行 `python prepare_models.py` 下载权重。
