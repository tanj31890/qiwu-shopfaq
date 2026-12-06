# v149 厂商字段选择与条件澄清

运行时入口是 `host.py`，使用 v148 相同的 CLI、公开档案、订单授权和网页前端。发布增量为同目录的 `host.py`、`compact.py`、`matrix.py`。这三个文件需要 v148 成品相同的 work 子目录布局。候选排序仅改变已核公开记录的显示顺序。此入口不加载学习器。

已确认商品的单问首屏最多列三个建议字段，双问每问最多两个。客户可以展开该问同来源的全部字段，也可以主动选择其他厂商原件。字段虽未排到前面，仍可展开查看。每个操作都通过原签名器绑定目录版本、端点和买家转录。读数时重新核对原件。已经选定一项后，其余子问获得新签名。

对于档案含机身颜色及称重配置两轴的资料，澄清会保留已有条件，并显示当前缺项。买家先在原话里明确完整型号时，可以用自然语言补上条件。如果型号只来自已验签商品页，而且网页下一轮没有再发商品页签名或型号，买家需点上轮显示的具体条件按钮。该路径不会把另一段会话中的商品当作当前商品。

## 冻结代码验证

各数分别来自网页接口和知识接口。不同测试的分母不同。

| 已开封测试 | 每个接口的结果 |
| --- | --- |
| 签名页展开同来源目录，打开字段并核对值、单位、型号、厂商 URL、定位和归档 SHA256；旧引用版本返回 404 | 14 个型号，149/149 |
| 原公开互动对照 | 6/6 个任务，8/8 个原件目标；7 项公开首答中自动答中 0 项 |
| 原颜色撤回澄清 | 1/1；同组旧版 0/1 |
| 原界面首屏按钮数量 | 单问 18→5，双问 22→7，两种称重陈述 19→2 或 3 |
| 新措辞、两轴、实物、订单、商品页脱离签名后的续接 | 6/6 |
| 显式从使用手册改查厂商其他原件，随后选择双问题的两个字段 | 两次选择后仍可逐条回读两个原件，旧按钮、换端和改转录均拒读 |

`final-catalogue/coverage.json`、`final-replay/http/summary.json`、`fault-final/results.json`、`final-source-switch/results.json` 是各项冻结源码回执。正式封存的独立体验面板由另一位审查人保管，以上内部对照不能代表该面板。

## 从工作区重放

以下命令在工作区根目录用与 v148 相同的 Python 运行。输出目录必须为新目录。

```powershell
python -B work/v149-choice/verify_catalogue.py work/v149-choice/recheck-catalogue
python -B work/v149-choice/fault_controls.py work/v149-choice/recheck-faults
python -B work/v149-choice/source_switch.py work/v149-choice/recheck-source
python -B work/v147-choice/evaluate_choice.py --host work/v149-choice/host.py --label compact-no-model --out work/v149-choice/recheck-opened
```
