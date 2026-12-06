# v149 本人订单退款状态引导

独立规则只处理匿名请求中的单一、明确本人订单的只读退款进度或到账查询。复用现有授权澄清格式，要求使用已授权的顾客账户进入本人订单详情。规则不查订单、不提交请求、不推断退款状态。公开退款政策、写入、代查、混合请求以及已有有据答复继续由原流程处理。

独立宿主为 host.py。整合时在原匿名 authority finalizer 返回后调用 refund.guide(commerce, route, payload, ordinary)，认证后的业务处理流程不调用此函数。保留与 v148 相同的无模型启动参数。

check.py 使用真实双端 HTTP 对 v148 与本入口比较。各端 4 条状态询问正确引导，其中 1 条携带服务端签发的合法商品页选项，7 条边界响应逐对象一致。22/22 通过，见 comparison.json。检查只使用自编问法，未访问密封评估。

Shopify 顾客账户退款状态参考：https://help.shopify.com/en/manual/customers/customer-accounts/upgrade/customization-options
