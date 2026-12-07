"""Link protected parts of the public workbench reply to the customer portal."""


def patch_browser(script, replace):
    marker='  function clarification(reply) {'
    text=replace(script,marker,'''  function requiresCustomerPortal(part) {
    if (part?.next_action?.kind === "customer_portal") return true;
    // Older saved chats predate the action. Recognize only their stock authorization replies.
    if (part?.missing?.includes("authorization")) return true;
    if (!part?.missing?.includes("order_id") || typeof part.text !== "string") return false;
    const prefixes = ["请在店铺用已授权的顾客会话选择本人订单，核对此项记录。",
      "请先使用顾客会话并选择自己的订单，再",
      "公开规格只能说明标准包装。请在店铺用已授权的顾客会话",
      "公开资料无法确认包裹实收。请在店铺用已授权的顾客会话"];
    return prefixes.some(prefix => part.text.startsWith(prefix));
  }
  function customerPortalLink() {
    const link = elem("a", "quiet-button", "进入模拟订单与售后");
    link.href = "/after-sales";
    link.referrerPolicy = "no-referrer";
    return link;
  }
''' + marker)
    text=replace(text,'    if (missing.has("order_id"))\n      addPicker("模拟订单",',
                 '''    const parts = Array.isArray(reply.parts) && reply.parts.length ? reply.parts : [reply];
    if (missing.has("order_id") && parts.some(part =>
        part?.missing?.includes("order_id") && !requiresCustomerPortal(part)))
      addPicker("模拟订单",''')
    text=replace(text,'      let hasPartCard = false;',
                 '      let hasPartCard = false;\n      let portalShown = false;')
    text=replace(text,'          if (part.handoff) section.append(handoffControl(message, part.handoff, index));',
                 '''          if (!portalShown && requiresCustomerPortal(part)) {
            section.append(customerPortalLink());
            portalShown = true;
          }
          if (part.handoff) section.append(handoffControl(message, part.handoff, index));''')
    text=replace(text,'      } else box.append(drawPart({...reply, text: message.content}, false));',
                 '''      } else {
        const part = {...reply, text: message.content};
        box.append(drawPart(part, false));
        if (requiresCustomerPortal(part)) box.append(customerPortalLink());
      }''')
    return replace(text,
                   '      if (!parts.some(p => p.handoff) && (reply.handoff || reply.action === "uncovered" || parts.some(p => p.action === "uncovered")))',
                   '''      const publicUncovered = (parts.length ? parts : [{...reply, text: message.content}]).some(part =>
        part.action === "uncovered" && !requiresCustomerPortal(part));
      if (!parts.some(p => p.handoff) && (reply.handoff || publicUncovered))''')
