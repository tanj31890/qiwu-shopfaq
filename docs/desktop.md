# 在电脑上运行绮物集

电脑负责模型推理和订单存储。桌面浏览器、电脑上的手机预览窗口和实体手机共用这项服务。Windows 上的课程环境为 64 位 Python 3.14，CPU 即可运行。首次准备模型需联网下载约 2.37 GB 权重，准备完成后，日常咨询可在本机离线运行。

在 PowerShell 中执行以下命令。直接调用虚拟环境中的解释器即可安装和启动：

```powershell
git clone --depth 1 https://github.com/tanj31890/qiwu-shopfaq.git
cd qiwu-shopfaq
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-windows-cpu.txt
.\.venv\Scripts\python.exe prepare_models.py
.\.venv\Scripts\python.exe 商城系统/start.py --demo-login
```

终端出现 `Local portal http://127.0.0.1:8761` 后，保持这个窗口运行，在同一台电脑打开 **[进入电脑版商城](http://127.0.0.1:8761/)**。下次使用只需在仓库根目录执行上面最后一行启动命令。按 Ctrl+C 可结束服务。

![电脑版商城首页，包含类目、搜索、商品对比与订单入口](figures/desktop.png)

**第一次体验可以从一笔已购订单开始。** 登录「顾客一」，进入「我的订单与售后」，选择订单 `CO-1101` 中的饼干，问「这款饼干是拿哪些东西做出来的？」。顾客用了日常说法，商品资料使用的字段名是「标签配料」。可以核对回复中提到的燕麦粉、黄油及资料出处，再追问「你刚才怎么说的？」观察客服如何找回上一条答复。

**顾客与管理员。** 顾客在订单中选择商品行、提问或申请退换。电脑管理员从首页进入管理界面；运行 `.\.venv\Scripts\python.exe 商城系统/start.py --demo-login --operator-key-path` 可查看本机管理员密钥文件的位置。管理员更新物流或审核后，顾客重新打开该订单即可查看进度。再次启动时沿用相同的 `--state-dir` 和登录模式，即可继续使用原订单。

## 启动时遇到问题

| 现象 | 操作 |
| --- | --- |
| PowerShell 找不到 `py` | 安装带 Python 启动器的 64 位 Python 3.14，重开 PowerShell；若 `python --version` 已显示 3.14，也可以用 `python -m venv .venv`。 |
| 下载权重时网络中断 | 重新执行 `prepare_models.py`。脚本会检查已完成的权重，只下载缺失或校验失败的文件；使用兼容镜像时可用 `--endpoint` 指定地址。 |
| 浏览器提示连接被拒绝 | 确认启动终端仍在运行，按终端显示的地址访问。默认端口已被其他程序占用时，在启动命令末尾加 `--port 8762`，访问 `http://127.0.0.1:8762/`，手机窗口对应路径为 `/mobile`。 |
| 第一次可以打开网页，但模型还在加载 | 在浏览器打开 [模型状态](http://127.0.0.1:8761/api/commerce/field-suggestions)，待 `enabled` 和 `ready` 均为 `true` 后再试上面的配料问题。 |

## 可选的口语理解模型

解压适合本机系统的 llama.cpp，下载约 2.5 GB 的本地口语理解权重。 [llama.cpp 下载](https://github.com/ggml-org/llama.cpp/releases) · [模型权重](https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/blob/a06e946bb6b655725eafa393f4a9745d460374c9/Qwen3-4B-Instruct-2507-Q4_K_M.gguf)

```text
python 商城系统/start.py --demo-login --scope-runner <llama-server路径> --scope-model <GGUF文件路径>
```

商城启动本地模型服务。排序模型拿不准时，口语理解模型核对用户请求的部件、边界和计量基准，只选择可回答的商品字段，或指出缺少的具体属性。系统从当前订单的资料中读取数值。物流、退款和售后仍使用订单记录。


[手机窗口与实体手机](mobile.md) · [实验复现](../训练与实验/课程报告复现/README.md) · [项目主页](../README.md)
