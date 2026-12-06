# 已确认商品的公开原件选择

从商品页发问时，原话指定了资料类型，首次答复遵守该限制。买家可以点击“另查……的全部厂商原件”，改用该型号已收录的其他公开资料。这一步展示中文字段说明、原表标签和适用口径。选择字段后，系统重新核对原件哈希并给出出处。双问可在同一会话依次选择，第二次答复会一并列出先前已查证的字段。

“另查”与字段读取均沿用应用的 `next_actions` 回复按钮和已有的 ItsDangerous 2.2.0。每个按钮绑定入口、目录版本、商品、原始问次和当前买家话轮。服务端最多保留 512 份短时选择记录，五分钟后需重新获取。每次点击都会给待完成的子问签发新按钮。交互参考公开会话系统的按钮标题与载荷设计。[ItsDangerous 时效签名](https://itsdangerous.palletsprojects.com/en/stable/timed/) · [Rasa 回复按钮](https://rasa.com/docs/reference/primitives/responses)

显式确认的历史条件会合并成模型输入的一个历史话轮。直接回复仍要求字段与适用条件有唯一的原件依据。相机色款和称重配置必须与档案中的两个条件同时一致。若工况缺项，界面可以列出该机身字段真正存在的组合供买家选择。有未核对的订单或实物问题时沿用原应用。

## 实测

以下为两个实际 HTTP 入口各自的受控结果。

| 项目 | 每入口结果 |
|---|---|
| LAN/WAN、两个频段、钻孔材质、上一轮所指字段 | 6/6 直接答对并回读原件 |
| 黑白机身 × 仅机身或含电池和卡 | 4/4 直接答对并回读原件 |
| 工况缺项、前后矛盾、当前异色、现场实测 | 4/4 保持未答，零错引 |
| 手册原问未覆盖，显式改来源后接连选两个字段 | 首轮和改来源均为零引用，两次选择后分别取得一条、两条正确原件 |
| 换入口、篡改历史、选择后提交旧按钮 | 均拒绝读取 |

真实 Edge 浏览器复核了同一双问。四次请求全部成功，只有第一次携带签名商品页，四次请求的消息数为 1、3、5、7；最终同时显示有效像素及镜头卡口两条厂商出处。浏览器回执在 `real-edge/browser.json`。公开端点测试在 `final/results.json` 和 `history-controls/results.json`。默认关闭跑完 34 项既有电商业务回归，见 `business.log`。

已开封的 v146 自然咨询回归仍为每入口公开首答 1/11、边界 2/5、完整双臂 0/6，错误引用和私域泄露均为零。见 `opened-v146/http/summary.json`。上述受控首答均有独立原件判据。模型同选只能说明与判据一致；交互读取属于买家显式选择后的结果。新盲测由独立评估目录记录。

## 运行

从工作区根目录执行。两个宿主共用课程应用的原始档案、底座和本地 Python 运行环境。缺少任何模型目录均可选择默认关闭方式启动原商城；离线实验选项为 `--nlu-mode shadow|verified`、`--nlu-engine v147`、`--nlu-model-dir work/v147-model/diverse`。本目录宿主沿用 v144 原始网站命令行的目录、数据库、端口与目录回执参数，工程验证脚本会自动配置。

```powershell
python -B -X utf8 work/v147-choice-route/check.py work/v147-choice-route/recheck-http --model work/v147-model/diverse
python -B -X utf8 work/v147-choice-route/browser_check.py work/v147-choice-route/recheck-edge --model work/v147-model/diverse
python -B -X utf8 work/v139-business-verification/replay.py work/v147-choice-route/host.py
```

工作区已有依赖目录为 `work/v141-training/local-deps`；本地 Python 未自行安装对应版本时可将该目录加入 `PYTHONPATH`。Edge 验证依赖本机浏览器和现有 Playwright。运行对照时使用新的输出目录。
