# 发行

记录模型能否从商城入口加载，以及运行此项实验时使用的模型与解析依赖。

## 本目录结构

| 文件或目录 | 用途 |
| --- | --- |
| `checkpoint-verification.json` | 检查点验证记录。可查看 `loaded`、`through_start_py`。 |
| `launch-acceptance.json` | 启动验收记录。可查看 `passed`、`scope`、`archive`、`verified_files`。 |
| `requirements-model.txt` | 依赖模型的文本资料。 |
| `requirements-parser-original.txt` | 依赖parser原始的文本资料。 |

## 配置与使用

结果文件可直接阅读。复查在线操作时，在仓库根目录准备商城模型，再运行 `python 商城系统/start.py --demo-login --port 18849 --state-dir runs/browser-store`。用浏览器访问本机 18849 端口；独立状态目录保存本次测试订单。
