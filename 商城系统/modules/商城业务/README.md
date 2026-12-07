# 从购物问题找到业务记录

“这款有货吗”和“我这单退到哪了”都可能出现在商品页。前者要确定所选规格，后者需要进入当前账号的订单。这里保存商城对商品范围、规格选择和订单查询的处理程序。把业务对象确定下来，问答模块才能在正确的范围内找字段。

## 目录结构

| 文件或子目录 | 作用 |
| --- | --- |
| `authority-runtime/`、`scope-runtime/`、`commerce-context/` | 处理账号权限、查询范围和当前业务上下文。 |
| `catalogue-runtime/`、`directory-runtime/`、`comparison-runtime/` | 商品目录、目录查询与商品比较的运行实现。 |
| `choice-route/`、`option-selection/`、`inventory-corrections/` | 选项路由、规格选择和库存查询中的尺码更正。 |
| `measurement-choices/`、`measurement-physical/`、`measurement-runtime/` | 区分所选尺寸、实物测量及尺寸查询的运行逻辑。 |
| `refund/`、`refund-choice/`、`refund-runtime/` | 处理退款问法、业务选项及退款流程。 |
| `delivery/`、`simulation-sim-runtime/` | 物流场景用例与商城场景运行程序。 |
| `README.md` | 本页，说明目录内容、使用入口与示例。 |

### 查退款进度与查退货条件

“我的退款走到哪一步”需要当前账号的申请记录；“什么情况下可以退”需要相应规则。前者从具体订单或申请进入，后者先确定商品与问题范围。阅读退款逻辑时，可先区分这两类输入，再选择订单状态或条件说明。

## 目录与业务问题

| 想了解的行为 | 阅读位置 | 从代码看什么 |
| --- | --- | --- |
| 顾客在一句话里改了尺码 | `inventory-corrections/stock_correction.py` | 用“更正一下”等表达定位保留的规格，避免把已否定的尺码也用于查库存。 |
| 顾客从商品页询问自己的退款进度 | `refund/refund.py` | 区分“我的退款到哪了”和一般退款政策；查询具体订单时引导顾客进入账号下的订单。 |
| 改变商品选择或比较对象 | `option-selection/`、`comparison-runtime/` | 前者提供选项比较及评估材料，后者包含比较场景的服务与检查入口。 |

## 在商城里对照业务结果

从仓库根目录用 `python 商城系统/start.py --demo-login --state-dir runs/shop-business` 启动服务。在顾客订单中选定一行，记下商品、成交规格和售后状态，再由管理员处理该笔申请，回到顾客页面查看结果。两端连接同一实例。若要自动回放这条流程，上一级“商城系统”的操作测试说明给出了获取本实例管理员密钥和运行用例的命令。

## 沿一次尺码更正阅读实现

在 `inventory-corrections/stock_correction.py` 找到 `active_stock_question`，对照原问句与更正后的库存问法。阅读时保留商品，分别标出被顾客否定的尺码和最后确认的尺码，这样可以区分理解规格与查询库存两个步骤。

**保留问句里的库存条件。** 在 `inventory-corrections/stock_correction.py` 中，尺码更正只在问句涉及库存时生效。处理“说错了，改查……”时沿用原问句里的库存和时间表述，替换顾客最后确认的尺码。这让下游查询仍能区分顾客问的是现货还是其他库存条件。

上一级：[商城问答的实现](../README.md)。
