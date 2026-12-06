"""Serve the original workbench with a small, source-pinned product picker integration."""
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

PIN="57fc0d833eb065ea550f2c07868ba7fc6138c3d3fb886b73e91704766d71eafe"


def patch(source,old,new):
    if source.count(old)!=1:
        raise ValueError("Unexpected workbench integration point")
    return source.replace(old,new)


def assets(site,target):
    shutil.copytree(site/"web",target)
    path=target/"app.js"
    if sha256(path.read_bytes()).hexdigest()!=PIN:
        raise ValueError("The workbench script differs from the approved source")
    script=path.read_text(encoding="utf8")
    script=patch(script,'  function clarification(reply) {','''  const productPickerRequest = "请选择要查厂商资料的商品。";
  function openManufacturerInquiry() {
    if (busy || !catalog) return;
    const session = fresh();
    state.chats.push(session);
    state.active = session.id;
    persist();
    renderSession();
    submitText(productPickerRequest);
  }
  function clarification(reply) {''')
    script=patch(script,'    const missing = new Set(reply.missing || []);','''    if ((reply.next_actions || []).some(a => a?.kind === "new_public_inquiry" && a.text === productPickerRequest)) {
      area.append(button("另开厂商资料，选择商品", "quiet-button", openManufacturerInquiry));
    }
    const missing = new Set(reply.missing || []);''')
    script=patch(script,'    suggestions.forEach(a => addReply(a.label, a.text));','''    if (reply.facts?.manufacturer_product_picker && suggestions.length > 6) {
      const search = elem("input");
      search.type = "search";
      search.placeholder = "筛选品牌或型号";
      search.setAttribute("aria-label", "筛选品牌或型号");
      const list = elem("div", "followups");
      const choices = suggestions.map(a => button(a.label, "quiet-button", () => submitText(a.text)));
      choices.forEach(control => list.append(control));
      const count = elem("span");
      count.setAttribute("role", "status");
      search.addEventListener("input", () => {
        const value = search.value.trim().toLocaleLowerCase();
        let shown = 0;
        choices.forEach((control, i) => {
          control.hidden = !suggestions[i].label.toLocaleLowerCase().includes(value);
          if (!control.hidden) shown += 1;
        });
        count.textContent = shown ? "" : "没有匹配的型号";
      });
      area.append(search, list, count);
    } else {
      suggestions.forEach(a => addReply(a.label, a.text));
    }''')
    script=patch(script,'const pageSelection = firstQuestion ? await selectionForPage(req.controller.signal) : null;',
                        'const pageSelection = firstQuestion && pending.content !== productPickerRequest ? await selectionForPage(req.controller.signal) : null;')
    script=patch(script,'    if (group.childNodes.length) welcome.append(group);','''    if (catalog) group.append(button("选择商品，查厂商资料", "suggestion", openManufacturerInquiry));
    if (group.childNodes.length) welcome.append(group);''')
    path.write_text(script,encoding="utf8")


@contextmanager
def enable(server,site,finalize):
    original=server.serve
    with TemporaryDirectory() as temp:
        root=Path(temp)
        assets(site,root/"web")
        # Only serve() reads the web directory from ROOT. Keep server.main's
        # data/database defaults and all other server-module paths intact.
        from types import FunctionType
        from inspect import signature
        def serve(*args,**kwargs):
            bound=signature(original).bind(*args,**kwargs)
            judge=bound.arguments.get("adjudicator")
            commerce=bound.arguments.get("commerce")
            http=original.__globals__["ThreadingHTTPServer"]
            def dispatch(address,handler):
                class ProductHandler(handler):
                    def reviewed_public(self,route,payload,response,*,verified_page_sku=None,turn_receipt=None):
                        result=super().reviewed_public(route,payload,response,verified_page_sku=verified_page_sku,turn_receipt=turn_receipt)
                        if not judge or not self.anonymous_shadow():
                            return result
                        return finalize(judge,commerce,route,payload,result,verified_page_sku)
                return http(address,ProductHandler)
            served=FunctionType(original.__code__,dict(original.__globals__,ROOT=root,ThreadingHTTPServer=dispatch),original.__name__,original.__defaults__,original.__closure__)
            served.__kwdefaults__=original.__kwdefaults__
            return served(*args,**kwargs)
        server.serve=serve
        try:
            yield
        finally:
            server.serve=original
