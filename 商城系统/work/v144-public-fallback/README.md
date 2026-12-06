# ShopFAQ v144 最终宿主

公开 Web 聊天与知识接口会区分厂商资料、本人订单记录、手持实物。匿名订单进度指向本人已授权的订单页。核对私有装箱记录还需要订单行。实测值和实物包装内容要求对应实物的测量、开箱或清点记录。混问中没有独立核准的商品证据时，用户可以另开厂商资料目录选择商品。

曾有一个 Web 错误。询问手里这箱有没有充电器、另一个物体的轮子是什么材质时，系统按“充电器”检索，合并两问，返回了另一件商品的型号、接口和售价。最终宿主只在原答复来自当前已装店铺目录的商品规格卡、提问实际需要检查具体实物时启用保护。新回答分别提示核实箱内物品、确认要查的商品型号。直接问该充电器接口仍可查到 USB-C 及其原目录引用。

签名订单聊天只在原有归属校验和历史日期截取完成后读取状态与整单实付，沿用原有状态和实付两个读取函数。服务复用该次已核准的订单快照，不会根据聊天输入补金额。商品行、退款、其他费用、写操作继续沿原业务流程。

## 运行和复验

该 `host.py` 使用相邻 `v144-state-http` 的 `host.py`、`authority_route.py`、`signed_summary.py`，以及 v143 成品原有依赖。课程成品应从自己的启动脚本调用该宿主。开发工作区复验可用以下命令，每次使用新的输出目录。

```powershell
python -B -X utf8 work/v144-public-fallback/verify.py contrast v144-card-comparison
python -B -X utf8 work/v144-public-fallback/verify.py signed v144-account-comparison
python -B -X utf8 work/v144-public-fallback/verify.py context v144-scope-controls
python -B -X utf8 work/v144-public-fallback/verify.py privacy v144-privacy-controls
python -B -X utf8 work/v144-public-fallback/verify.py opened_audit v144-ergotron-regression
python -B -X utf8 work/v139-business-verification/replay.py work/v144-public-fallback/host.py
```

[错误商品卡双入口对照](final-contrast/summary.json)记录原错误和受保护产品问答的正文、字段及引用。[签名回执](final-signed/summary.json)记录相同三个自建问法在 v143 和候选上的结果：原来均未同时获得状态及金额，修复后两项均与真实本地测试账户的 GET 记录一致，包括一项历史日期查询。跨账户获 404，匿名获 401。独立审查的其他自然问法仍会缺项，这三个控制不能代表日常措辞的成功率。

[开封 Ergotron 回归](final-opened_audit/adjudicated.json)在两个入口分别测得订单澄清 3/3、实物处理 2/2，厂商首答 6/15，完整会话 10/20，错误公开引用 0；它是已知问题的回归。原三品牌首答每入口 19/25，第二组三品牌 4/20，历史面板 0/22。当前覆盖不足以证明跨商品自然话术的一般首答能力。
