# 从模型预测到顾客操作

报告中的商城接口实验按顾客实际收到的回答计分。这里的用例还检查界面是否把正确的商品、规格和账号交给接口。读者可以沿着一笔订单依次检查三件事。

| 要复查的问题 | 程序与资料 | 观察点 |
| --- | --- | --- |
| 从手机窗口返回桌面后，是否仍是同一笔订单？ | `mobile-preview.py` | 切换三档宽度，保留搜索内容，登录后在两种布局中查看同一订单。 |
| 包装里的数量与顾客购买件数能否区分？ | `package-blind/` 的题面、参考回执和评测程序 | 对照所选商品、字段、数量和单位，单独检查资料缺项。 |
| 管理员处理后顾客看到了什么？ | `account-admin-workflow.py` | 用同一服务的管理员密钥操作，在顾客侧检查结果。 |

## 验证电脑上的手机窗口

从仓库根目录安装商城依赖并运行 `python prepare_models.py`。启动独立订单库后，保持服务窗口打开。

```sh
python 商城系统/start.py --demo-login --port 18849 --state-dir runs/browser-store
```

在另一个终端使用同一 Python 环境运行：

```sh
python -m pip install playwright==1.57.0
python -m playwright install chromium firefox webkit
python 商城系统/checks/mobile-preview.py http://127.0.0.1:18849
```

用例会输入商品名，依次切换三档宽度，登录顾客一并打开订单，再返回桌面查看同一笔订单。每种浏览器通过后各输出一行结果。
