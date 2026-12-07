"""Mount browser order service and the optional read-only field ranking lane."""

from contextlib import contextmanager
from gzip import compress
from hashlib import sha256
from inspect import signature
from pathlib import Path
import json
import os
import re
import runpy
import sys
from threading import Lock
from urllib.parse import parse_qs, quote, urlsplit


HERE=Path(__file__).resolve().parent
PRODUCT_PICTURE = re.compile(r"/(catalogue-images|catalogue-details|sample-images)/([A-Za-z0-9_-]+\.webp)")
WORK=HERE.parent
sys.path[:0]=[str(WORK/'v168-runtime'),str(WORK/'v167-runtime'),str(WORK/'v169-model')]
from sim_dimensions import catalogue
from space import execute,previous
sys.path.insert(0,str(WORK/'v169-recovery'))
import field_proof
from field_ranking_cache import shared_model as field_suggestions
import product_console
import net_measure_price
from quote_pack_scope import comparable_prices, price_scope, requested_size_offers
import purchase_catalogue
import interface_catalogue
from store_catalogue import assortment, sourced_documents, storefront, selection_scope
from variant_document_scope import document_handoff
from demo_orders import DemoOrders, OrderError
import demo_exchange
import receipt_issues
import store_workbench
from store_order_consult import order_reply
from store_order_semantics import HISTORY_LIMIT, LEGACY_HISTORY_LIMIT

OPERATOR_EXCHANGES = "/api/operator/store-exchanges"
OPERATOR_RETURNS = "/api/operator/store-returns"
OPERATOR_CLAIM = re.compile(r"/api/operator/store-(exchanges|returns)/([A-Z]{2}-[A-F0-9]{32})(/transition)?")
OPERATOR_ISSUES = "/api/operator/store-issues"
OPERATOR_ISSUE = re.compile(OPERATOR_ISSUES + r"/(MI-[A-F0-9]{14})(/transition)?")
OPERATOR_LOGISTICS = "/api/operator/store-logistics"
OPERATOR_WORKBENCH = "/api/operator/store-workbench"
CONSULTATION_QUESTION_LIMIT = 140


def consultation_history(records, first_round=None):
    limit = LEGACY_HISTORY_LIMIT if first_round is None else HISTORY_LIMIT
    if (type(records) is not list or len(records) > limit or first_round is not None
            and (type(first_round) is not int or not 0 <= first_round <= 2**31 - 1 - len(records))):
        raise OrderError("咨询历史无效，请重新打开订单详情。")
    for turn in records:
        if (type(turn) is not dict or not {"question","context_question"} <= turn.keys() <= {"question","context_question","followup"}
                or any(type(turn[key]) is not str or len(turn[key]) > CONSULTATION_QUESTION_LIMIT
                       for key in ("question","context_question"))):
            raise OrderError("咨询历史无效，请重新打开订单详情。")
        if "followup" in turn:
            offered = turn["followup"]
            if (type(offered) is not dict or offered.keys() != {"kind","fields"}
                    or offered["kind"] not in ("purchase_fields","document_fields")
                    or type(offered["fields"]) is not list or not 1 <= len(offered["fields"]) <= 6
                    or any(type(field) is not str or not 1 <= len(field.strip()) <= 48 for field in offered["fields"])):
                raise OrderError("咨询历史无效，请重新打开订单详情。")
    return records


def catalogue_encoding(header):
    weights={}
    for entry in header.lower().split(","):
        name,*parameters=entry.split(";")
        name=name.strip()
        if name not in ("gzip","identity","*"):
            continue
        quality=1.0
        for parameter in parameters:
            key,_,value=parameter.partition("=")
            if key.strip()=="q":
                try:
                    quality=float(value)
                except ValueError:
                    quality=0.0
                break
        weights[name]=quality if 0<=quality<=1 else 0.0
    gzip=weights.get("gzip",weights.get("*",0))
    identity=weights.get("identity",0 if weights.get("*")==0 else 1)
    if gzip>0 and gzip>=identity:
        return "gzip"
    return "identity" if identity>0 else None


def install():
    install_comparison=runpy.run_path(str(WORK/'v167-runtime/host.py'))['install']
    extras=product_console.extra_documents()
    store_records=(*catalogue(),*extras,*purchase_catalogue.documents(),*interface_catalogue.documents(),
                   *assortment(product_console.public_value), *sourced_documents(product_console.public_value))
    groups=storefront(store_records)
    cached = HERE/'catalogue-images'/'sources.json'
    cover_sources = json.loads(cached.read_bytes()) if cached.is_file() else {}
    details = HERE/'catalogue-details'/'sources.json'
    detail_sources = json.loads(details.read_bytes()) if details.is_file() else {}
    for group in groups:
        key = group['id']
        if key in cover_sources and (HERE/'catalogue-images'/f'{key}.webp').is_file():
            group.update(cover=f'/catalogue-images/{key}.webp', cover_source=cover_sources[key])
        elif not group['source_url'] and (HERE/'sample-images'/f'{key}.webp').is_file():
            group['image'] = f'/sample-images/{key}.webp'
        photos = [group['image'], *group['gallery'], *(v['image'] for v in group['variants'])]
        local_details = {url:f'/catalogue-details/{detail_sources[url]}' for url in photos if url in detail_sources}
        if local_details:
            group['detail_images'] = local_details
    variants={variant["id"]: {**variant,"category":group["category"]} for group in groups for variant in group["variants"]}
    sibling_offers={variant["id"]:group["variants"] for group in groups for variant in group["variants"]}
    product_groups={variant["id"]:group for group in groups for variant in group["variants"]}
    source_docs={doc["id"]:doc for doc in store_records if doc["status"]=="active"}

    def operator_storefront(sku, *, attributes=None, reference=None):
        group, variant = product_groups.get(sku), variants.get(sku)
        if group is None or attributes is not None and variant["attributes"] != attributes:
            return None
        if reference and any(source_docs[sku].get(key)!=reference.get(key)
                             for key in ("product", "condition", "source")):
            return None
        # A variant-specific image takes precedence. A family picture is only
        # shown with a family caption, so it cannot imply a purchased colour.
        sample = not group["source_url"]
        choices = [(variant["image"], "目录规格图"),
                   (group.get("cover") or group["image"], "示例商品图" if sample else "目录商品图")]
        photos = []
        for url,label in choices:
            if not url:
                continue
            local = group.get("detail_images", {}).get(url, url)
            picture = PRODUCT_PICTURE.fullmatch(local)
            if picture and (HERE/picture[1]/picture[2]).is_file():
                url = local
            elif not url.startswith("https://"):
                continue
            if all(photo["url"] != url for photo in photos):
                photos.append(dict(url=url,label=label))
        return dict(href="/shop#product/"+quote(sku,safe=""), photos=photos, fields=variant["details"])

    option_labels=json.loads((HERE/'store-option-translations.json').read_bytes())
    store_items=json.dumps({"products": groups},ensure_ascii=False).encode("utf8")
    store_records=product_console.with_travel_evidence(store_records)
    store_records=product_console.with_art_evidence(store_records)
    store_records=product_console.with_writing_evidence(store_records)
    consultation_docs={doc["id"]:doc for doc in store_records if doc["status"]=="active"}
    order_guides=json.loads((HERE/"store-product-guides.json").read_bytes())
    component_evidence={row["id"]: row["fields"] for row in store_records
                        if row.get("writing_evidence") or row.get("art_evidence")}
    packing_lists = {row["id"]: field for row in store_records if row["status"] == "active"
                     for field in ("随附物品", "内含物品", "包装清单") if field in row["fields"]}
    install_comparison.__globals__.update(HERE=HERE,CATALOGUE=store_records,execute=execute)
    install_comparison()
    import web_overlay
    from customer_portal_web import patch_browser

    original_assets=web_overlay.assets
    original_enable=web_overlay.enable

    def assets(site,target):
        original_assets(site,target)
        app=target/'app.js'
        script=patch_browser(app.read_text(encoding='utf8'),web_overlay.patch)
        script=web_overlay.patch(script, 'elem("span", "welcome-mark", "问")', 'elem("span", "welcome-mark speech-icon")')
        script=web_overlay.patch(script, '有什么想了解的？', '有什么可以帮你？')
        script=web_overlay.patch(script, '咨询商品和售后规则，或输入模拟订单号查询进度。', '选择一个常见问题，或直接在下方描述你遇到的情况。')
        script=web_overlay.patch(script, 'const add = (title, subject, question) => {', 'const add = (intent, title, subject, question) => {')
        script=web_overlay.patch(script, '        const label = elem("span");', '        b.dataset.intent = intent;\n        const label = elem("span");')
        for label,intent in (("查物流","delivery"),("核对退货条件","returns"),("查商品规格","specification"),("问发货时效","timing")):
            script=web_overlay.patch(script, f'add("{label}",', f'add("{intent}", "{label}",')
        script=web_overlay.patch(script,
            '      waiting.append(button("停止等待",',
            """      const dots = elem("span", "waiting-dots");
      dots.setAttribute("aria-hidden", "true");
      for (let i = 0; i < 3; i++) dots.append(elem("i"));
      waiting.prepend(dots);
      waiting.append(button("停止等待",""")
        script=web_overlay.patch(script,
            '        persist(); renderSession();\n        if (req.fromAction',
            """        persist(); renderSession();
        if (chat.messages.at(-1)?.role === "assistant")
          $("chat-body").lastElementChild?.classList.add("reply-arrived");
        if (req.fromAction""")
        app.write_text(script,encoding='utf8')
        index=target/'index.html'
        text=index.read_text(encoding='utf8')
        from purchased_model_report import render_report
        report_panel='<section id="results-panel" class="card library" hidden>'
        text=web_overlay.patch(text,report_panel,report_panel+render_report())
        index.write_text(web_overlay.patch(text,'<!-- service-navigation -->','<a href="/after-sales">订单与售后</a>'),encoding='utf8')

    @contextmanager
    def enable(server,site,finalize):
        from support import SupportError
        from commerce_access import CustomerAccess
        from commerce_errors import CommerceError
        from initial_logistics import InitialLogistics
        from initial_store_orders import InitialStoreOrders, is_initial

        base_serve = server.serve

        demo_ids={'demo-01': 'CUST001', 'demo-02': 'CUST002'}
        demo_db=os.environ.get('SHOPFAQ_DEMO_ACCESS_DB')
        demo_access=CustomerAccess(demo_db,demo_ids.values()) if demo_db else None
        orders=DemoOrders(Path(demo_db).with_name("store-orders.sqlite3"),groups) if demo_db else None
        initial_orders=None
        initial_delivery=None
        catalogue_lock=Lock()
        catalogue_reservations=None
        catalogue_body=store_items
        catalogue_tag=None
        catalogue_compressed=None

        def catalogue_snapshot(encoding):
            nonlocal catalogue_reservations,catalogue_body,catalogue_compressed,catalogue_tag
            with catalogue_lock:
                if orders is not None:
                    reserved=orders.inventory()
                    if reserved!=catalogue_reservations:
                        catalogue_body=json.dumps({"checkout":True,"products":[{**group,"variants":[
                            {**variant,"stock":max(0,variant["stock"]-reserved.get(variant["id"],0))}
                            for variant in group["variants"]]} for group in groups]},ensure_ascii=False).encode("utf8")
                        catalogue_reservations=reserved
                        catalogue_compressed=None
                        catalogue_tag=None
                if catalogue_tag is None:
                    catalogue_tag='W/"'+sha256(catalogue_body).hexdigest()+'"'
                if encoding=="gzip":
                    if catalogue_compressed is None:
                        catalogue_compressed=compress(catalogue_body,compresslevel=3,mtime=0)
                    return catalogue_compressed,catalogue_tag
                return catalogue_body,catalogue_tag

        motion_script=(HERE/'store-motion.js').read_bytes()
        locale_script=(HERE/'store-locale.js').read_bytes()
        compare_assets={'/compare-shop.js':((HERE/'compare-shop.js').read_bytes(),'text/javascript; charset=utf-8'),
                        '/shop-brand.css':((HERE/'shop-brand.css').read_bytes(),'text/css; charset=utf-8'),
                        '/operator-desk.css':((HERE/'operator-desk.css').read_bytes(),'text/css; charset=utf-8'),
                        '/operator-catalog.css':((HERE/'operator-catalog.css').read_bytes(),'text/css; charset=utf-8'),
                        '/operator-catalog.js':((HERE/'operator-catalog.js').read_bytes(),'text/javascript; charset=utf-8'),
                        '/store-account.js':((HERE/'store-account.js').read_bytes(),'text/javascript; charset=utf-8'),
                        '/store-source-links.js':((HERE/'store-source-links.js').read_bytes(),'text/javascript; charset=utf-8'),
                        '/store-product-source-status.js':(b'export default '+(WORK/'v169-recovery'/'product-source-status.json').read_bytes(),'text/javascript; charset=utf-8'),
                        '/store-bottle-specs.json':((WORK/'v169-recovery'/'bottle-specs.json').read_bytes(),'application/json; charset=utf-8'),
                        '/store-peripheral-specs.json':((WORK/'v169-recovery'/'peripheral-specs.json').read_bytes(),'application/json; charset=utf-8'),
                        '/store-writing-supply-specs.json':((WORK/'v169-recovery'/'writing-supply-specs.json').read_bytes(),'application/json; charset=utf-8'),
                        '/store-bottle-care.json':((WORK/'v169-recovery'/'bottle-care.json').read_bytes(),'application/json; charset=utf-8'),
                        '/store-preparation-guides.json':((WORK/'v169-recovery'/'preparation-guides.json').read_bytes(),'application/json; charset=utf-8'),
                        '/store-art-supply-specs.json':((WORK/'v169-recovery'/'art-supply-specs.json').read_bytes(),'application/json; charset=utf-8'),
                        '/store-travel-organizer-specs.json':((WORK/'v169-recovery'/'travel-organizer-specs.json').read_bytes(),'application/json; charset=utf-8'),
                        '/store-travel-bundle-contents.json':((WORK/'v169-recovery'/'travel-bundle-contents.json').read_bytes(),'application/json; charset=utf-8'),
                        '/store-wall-light-specs.json':((WORK/'v169-recovery'/'wall-light-specs.json').read_bytes(),'application/json; charset=utf-8'),
                        '/store-compare-state.js':((HERE/'store-compare-state.js').read_bytes(),'text/javascript; charset=utf-8'),
                        '/compare-page.css':((HERE/'compare-page.css').read_bytes(),'text/css; charset=utf-8'),
                        '/store-taxonomy.js':((HERE/'store-taxonomy.js').read_bytes(),'text/javascript; charset=utf-8'),
                        '/store-media.js':((HERE/'store-media.js').read_bytes(),'text/javascript; charset=utf-8'),
                        '/store-local-photos.js':((HERE/'store-local-photos.js').read_bytes(),'text/javascript; charset=utf-8'),
                        '/store-market-scenes.js':((HERE/'store-market-scenes.js').read_bytes(),'text/javascript; charset=utf-8'),
                        '/store-scene-previews.js':((HERE/'store-scene-previews.js').read_bytes(),'text/javascript; charset=utf-8'),
                        '/store-image-choices.js':((HERE/'store-image-choices.js').read_bytes(),'text/javascript; charset=utf-8'),
                        '/store-consult-check.js':((HERE/'store-consult-check.js').read_bytes(),'text/javascript; charset=utf-8'),
                        '/store-browse.css':((HERE/'store-browse.css').read_bytes(),'text/css; charset=utf-8'),
                        '/store-basket.css':((HERE/'store-basket.css').read_bytes(),'text/css; charset=utf-8'),
                        '/after-sales-page.css':((WORK/'v169-after-ui/after-sales-page.css').read_bytes(),'text/css; charset=utf-8'),
                        '/store-sprig.webp':((HERE/'store-sprig.webp').read_bytes(),'image/webp'),
                        '/store-bluebells.webp':((HERE/'store-bluebells.webp').read_bytes(),'image/webp'),
                        '/store-autumn.webp':((HERE/'store-autumn.webp').read_bytes(),'image/webp'),
                        '/store-daybook.webp':((HERE/'store-daybook.webp').read_bytes(),'image/webp'),
                        '/store-wardrobe-window.webp':((HERE/'store-wardrobe-window.webp').read_bytes(),'image/webp'),
                        '/store-wardrobe-curtain.webp':((HERE/'store-wardrobe-curtain.webp').read_bytes(),'image/webp'),
                        '/store-wardrobe-shirt.webp':((HERE/'store-wardrobe-shirt.webp').read_bytes(),'image/webp'),
                        '/store-wardrobe-cardigan.webp':((HERE/'store-wardrobe-cardigan.webp').read_bytes(),'image/webp'),
                        '/store-wardrobe-linen.webp':((HERE/'store-wardrobe-linen.webp').read_bytes(),'image/webp'),
                        '/store-wardrobe-dress.webp':((HERE/'store-wardrobe-dress.webp').read_bytes(),'image/webp'),
                        '/store-wardrobe-skirt.webp':((HERE/'store-wardrobe-skirt.webp').read_bytes(),'image/webp'),
                        '/store-wardrobe-voile.webp':((HERE/'store-wardrobe-voile.webp').read_bytes(),'image/webp')}
        compare_assets.update({f'/{asset.name}': (asset.read_bytes(), 'image/webp')
                               for asset in HERE.glob('store-mist-*.webp')})
        compare_assets.update({f'/store-thumbs/{asset.name}':(asset.read_bytes(),'image/webp')
                               for asset in (HERE/'store-thumbs').glob('*.webp')})
        compare_assets['/mobile']=((HERE/'mobile.html').read_bytes(),'text/html; charset=utf-8')
        store_page=(HERE/'store.html').read_bytes()
        store_script=(HERE/'store.js').read_bytes()
        store_style=(HERE/'store.css').read_bytes()
        store_saved=(HERE/'store-saved.js').read_bytes()

        html=(WORK/'v169-after-ui/after-sales.html').read_bytes()
        script=(WORK/'v169-after-ui/after-sales.js').read_bytes()
        field_help=(HERE/'field-help.js').read_bytes()
        mascot=(HERE/'shopfaq-mascot.webp').read_bytes()
        original_http=server.ThreadingHTTPServer

        def dispatch(address,handler):
            class StoreHandler(handler):
                def send_catalogue(self):
                    encoding=catalogue_encoding(",".join(self.headers.get_all("Accept-Encoding",[])))
                    if encoding is None:
                        return self.write_response(406,b"","application/json; charset=utf-8")
                    try:
                        body,tag=catalogue_snapshot(encoding)
                    except OrderError as error:
                        return self.send_json(error.status,{"error":str(error)})
                    validators=",".join(self.headers.get_all("If-None-Match",[])).strip()
                    unchanged=validators=="*" or tag[2:] in re.findall(r'(?:W/)?("[^"]*")', validators)
                    # Browsers use entity tags to revalidate HTTP/1.1 catalogue responses.
                    self.protocol_version="HTTP/1.1"
                    self.send_response(304 if unchanged else 200)
                    self.send_header("Connection","close")
                    self.send_header("ETag",tag)
                    self.send_header("Cache-Control","private, no-cache")
                    self.send_header("Referrer-Policy","no-referrer")
                    self.send_header("X-Content-Type-Options","nosniff")
                    self.send_header("Vary","Accept-Encoding")
                    if unchanged:
                        self.end_headers()
                        return
                    self.send_header("Content-Type","application/json; charset=utf-8")
                    self.send_header("Content-Length",str(len(body)))
                    if encoding=="gzip":
                        self.send_header("Content-Encoding","gzip")
                    self.end_headers()
                    try:
                        self.wfile.write(body)
                    except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):
                        pass

                def local_origin(self):
                    host=self.headers.get("Host")
                    origin=self.headers.get("Origin")
                    allowed={f"127.0.0.1:{address[1]}", f"localhost:{address[1]}"}
                    return self.client_address[0]=="127.0.0.1" and host in allowed and origin in (None,f"http://{host}")

                def store_operator_request(self, url, method):
                    try:
                        self.require_local_origin()
                        self.require_operator()
                        if url.path==OPERATOR_WORKBENCH and method=="GET":
                            filters=parse_qs(url.query,keep_blank_values=True)
                            pages=filters.get("page",["1"])
                            if filters.keys()-{"page"} or len(pages)!=1 or not re.fullmatch(r"[1-9][0-9]{0,8}",pages[0]):
                                raise OrderError("请选择有效的待办页码。")
                            return self.send_json(200,store_workbench.operator_workbench(orders,initial_orders,int(pages[0])))
                        if url.path==OPERATOR_LOGISTICS:
                            if method=="GET":
                                filters=parse_qs(url.query,keep_blank_values=True)
                                if "id" in filters:
                                    ids=filters["id"]
                                    if filters.keys()-{"id"} or len(ids)!=1 or not ids[0]:
                                        raise OrderError("请选择一笔有效订单。")
                                    result=store_workbench.operator_shipments(orders,initial_orders,ids[0])
                                    return self.send_json(200,{"order":result})
                                pages=filters.get("page",["1"])
                                queries=filters.get("q",[""])
                                stages=filters.get("stage",[""])
                                if (filters.keys()-{"page","q","stage"} or any(len(values)!=1 for values in (pages,queries,stages))
                                        or not re.fullmatch(r"[1-9][0-9]{0,8}",pages[0]) or len(queries[0])>120
                                        or stages[0] not in ("","pending","shipped","out_for_delivery","received","cancelled")):
                                    raise OrderError("请选择有效的订单筛选条件。")
                                return self.send_json(200,store_workbench.search_shipments(
                                    orders,initial_orders,int(pages[0]),queries[0],stages[0]))
                            if method=="POST" and not url.query:
                                if orders is None:
                                    raise OrderError("本次启动未启用购物订单。",404)
                                body = self.read_json(8192)
                                if initial_delivery is not None and type(body) is dict and is_initial(body.get("order_id")):
                                    initial_delivery.update(body)
                                    result = store_workbench.operator_shipments(orders, initial_orders, body["order_id"])
                                else:
                                    result = orders.update_logistics(body)
                                return self.send_json(200,{"order":result})
                            raise OrderError("未找到物流处理入口。",404)
                        if orders is None:
                            raise OrderError("本次启动未启用购物订单。",404)
                        if url.path==OPERATOR_ISSUES and method=="GET":
                            filters=parse_qs(url.query,keep_blank_values=True)
                            statuses=filters.get("status",[""])
                            if set(filters)-{"status"} or len(statuses)!=1 or statuses[0] not in ("","submitted","reviewing","resolved","withdrawn"):
                                raise OrderError("请选择有效的收货工单状态。")
                            with orders.connect() as db:
                                issues=receipt_issues.records(db)
                            return self.send_json(200,{"issues":[item for item in issues if not statuses[0] or item["status"]==statuses[0]]})
                        if issue_route:=OPERATOR_ISSUE.fullmatch(url.path):
                            issue_id,change=issue_route.groups()
                            if not url.query and method=="GET" and not change:
                                with orders.connect() as db:
                                    item=receipt_issues.detail(db,issue_id)
                                    item["product_detail"]=orders.operator_line(db,item["order_id"],item["sku"],operator_storefront)
                                return self.send_json(200,{"issue":item})
                            if not url.query and method=="POST" and change:
                                item=receipt_issues.transition(orders,issue_id,self.read_json(8192))
                                return self.send_json(200,{"issue":item})
                            raise OrderError("未找到收货工单处理入口。",404)
                        if url.path in (OPERATOR_EXCHANGES, OPERATOR_RETURNS) and method=="GET":
                            filters=parse_qs(url.query,keep_blank_values=True)
                            statuses=filters.get("status",[""])
                            if set(filters)-{"status"} or len(statuses)!=1:
                                raise OrderError("请选择有效的申请状态。")
                            kind = "return" if url.path == OPERATOR_RETURNS else "exchange"
                            return self.send_json(200,{"claims":demo_exchange.operator_list(orders,statuses[0],kind=kind)})
                        match=OPERATOR_CLAIM.fullmatch(url.path)
                        if not match or url.query:
                            raise OrderError("未找到退换货处理入口。",404)
                        source,claim_id,transition=match.groups()
                        kind = "return" if source == "returns" else "exchange"
                        if method=="GET" and not transition:
                            with orders.connect() as db:
                                claim=demo_exchange.read_claims(orders,db,claim_id,kind=kind)
                                claim["product_detail"]=orders.operator_line(db,claim["order_id"],claim["sku"],operator_storefront)
                            return self.send_json(200,{"claim":claim})
                        if method=="POST" and transition:
                            result=demo_exchange.operator_transition(orders,claim_id,self.read_json(8192),kind=kind)
                            return self.send_json(200,{"claim":result})
                        raise OrderError("未找到退换货处理入口。",404)
                    except (SupportError,CommerceError,OrderError) as exc:
                        return self.send_json(exc.status,{"error":str(exc)})

                def demo_orders(self, route, method):
                    if not self.local_origin():
                        return self.send_json(403,{"error":"请从本机店铺页面操作。"})
                    unified=route=="/api/store/orders" or route.startswith("/api/store/orders/")
                    action=route.removeprefix("/api/store/orders" if unified else "/api/store/demo-orders")
                    access=initial_orders.commerce.access if initial_orders else demo_access
                    if access is None:
                        return self.send_json(404,{"error":"本次启动未启用订单服务。"})
                    try:
                        owner=access.authenticate(self.headers.get("Authorization"))
                        if unified and action=="/notifications" and method=="GET":
                            if urlsplit(self.path).query:
                                raise OrderError("通知入口不接受筛选字段。")
                            return self.send_json(200,{"notifications":store_workbench.customer_notifications(
                                owner,orders,initial_orders)})
                        if action=="" and method=="GET":
                            saved=orders.list(owner) if orders else []
                            if unified and initial_orders:
                                saved.extend(initial_orders.list(owner,include_pending=True))
                                saved.sort(key=lambda row: (row["created"],row["id"]),reverse=True)
                            return self.send_json(200,{"orders":saved})
                        if action=="/detail" and method=="GET":
                            params=parse_qs(urlsplit(self.path).query).get("id",[])
                            if len(params)!=1:
                                raise OrderError("请选择一个订单。")
                            target=initial_orders if is_initial(params[0]) else orders
                            if target is None:
                                raise OrderError("未找到该订单。",404)
                            return self.send_json(200,{"order":target.detail(owner,params[0])})
                        body=self.read_json({"/return":32768,"/consult":524288}.get(action,8192))
                        seeded=initial_orders if type(body) is dict and is_initial(body.get("order_id")) else None
                        if (action=="/consult" and type(body) is dict and
                            {"order_id","sku","question"} <= body.keys() <=
                            {"order_id","sku","question","previous_question","history","history_start"}):
                            question,sku=body["question"],body["sku"]
                            previous_question=body.get("previous_question")
                            if (type(sku) is not str or type(question) is not str
                                    or len(question)>CONSULTATION_QUESTION_LIMIT or not question.strip()):
                                raise OrderError("请选择订单商品并填写不超过 140 字的问题。")
                            if previous_question is not None and (type(previous_question) is not str
                                                                  or len(previous_question)>CONSULTATION_QUESTION_LIMIT):
                                raise OrderError("上一条咨询内容无效。")
                            history_start=body.get("history_start")
                            history=consultation_history(body.get("history",[]),history_start)
                            purchase=None
                            if seeded:
                                order=seeded.detail(owner,body["order_id"])
                                source=seeded.order(owner,order["id"])
                                raw_line=seeded.selected_line(source,sku)
                                line=next(row for row in order["lines"] if row["sku"]==sku)
                                purchase=(seeded.catalog,raw_line)
                                doc=seeded.reference(raw_line)
                                sku=doc["id"] if doc else None
                                compatible=sku in variants
                            elif orders:
                                order,line=orders.consultation_line(owner,body["order_id"],sku,received_only=not unified)
                                compatible=sku in variants and variants[sku]["attributes"]==line["attributes"]
                            else:
                                raise OrderError("未找到该订单。",404)
                            group=product_groups.get(sku) if compatible else None
                            document=consultation_docs.get(sku) if compatible else None
                            guide=order_guides.get(group["id"]) if group else None
                            if guide and guide["product_url"]!=group["source_url"]:
                                guide=None
                            if compatible:
                                variant=variants[sku]
                                if document_handoff(question,variant,sibling_offers[sku],option_labels):
                                    return self.send_json(200,{"text":"这条问题涉及不同商品规格。请先选择要核对的成交规格。",
                                                               "method":"scope"})
                                if previous_question and document_handoff(previous_question,variant,sibling_offers[sku],option_labels):
                                    previous_question=None
                                valid_history=[]
                                checked_context={}
                                for turn in history:
                                    for value in (turn["question"],turn["context_question"]):
                                        if value and value not in checked_context:
                                            checked_context[value]=document_handoff(value,variant,sibling_offers[sku],option_labels)
                                    wrong_variant=any(checked_context.get(turn[key]) for key in ("question","context_question"))
                                    # Keep the position of a question about a different variant.
                                    valid_history.append({"question":"","context_question":""} if wrong_variant else turn)
                                history=valid_history
                            mode=field_suggestions.status()
                            if mode["enabled"] and not mode["ready"]:
                                return self.send_json(503,{"code":"consultation_model_loading",
                                                           "error":"商品模型正在加载，请稍后重试。"},retry_after=2)
                            return self.send_json(200,order_reply(
                                order,line,question.strip(),document,field_suggestions,group=group,guide=guide,
                                labels=option_labels,previous=previous_question,purchase=purchase,history=history,
                                history_start=history_start,
                            ))
                        if seeded:
                            if action == "/advance" and initial_delivery is not None:
                                initial_delivery.update(body, owner=owner)
                                return self.send_json(200,{"order":seeded.detail(owner,body["order_id"])})
                            if action=="/after-sales-quote" and body.keys()=={"order_id","sku","kind","quantity","opened"}:
                                seeded.order(owner,body["order_id"])
                                return self.send_json(200,{"quote":seeded.quote(owner,**body)})
                            return self.send_json(200,{"order":seeded.change(owner,body["order_id"],action,body)})
                        if orders is None:
                            raise OrderError("本次启动未启用下单。",404)
                        if route=="/api/store/demo-orders/quote" and type(body) is dict and set(body)=={"lines"}:
                            return self.send_json(200,orders.quote(body["lines"],owner))
                        if (route=="/api/store/demo-orders" and type(body) is dict
                            and {"lines","request"} <= body.keys() <= {"lines","request","destination_id","quoted_prices"}):
                            if "destination_id" in body and type(body["destination_id"]) is not str:
                                raise OrderError("请选择有效的收货点。")
                            if "quoted_prices" in body and type(body["quoted_prices"]) is not dict:
                                raise OrderError("请重新核对清单中各规格的价格。")
                            return self.send_json(200,{"order":orders.place(owner,body["request"],body["lines"],
                                body.get("destination_id"),quoted_prices=body.get("quoted_prices"))})
                        if route=="/api/store/demo-orders/cancel" and type(body) is dict and set(body)=={"order_id"}:
                            return self.send_json(200,{"order":orders.cancel(owner,body["order_id"])})
                        if route=="/api/store/demo-orders/cancel-line" and type(body) is dict and set(body)=={"order_id","request","sku","quantity","expected"}:
                            return self.send_json(200,{"order":orders.cancel_line(owner,**body)})
                        if route=="/api/store/demo-orders/delivery" and type(body) is dict and set(body)=={"order_id","destination_id","previous_destination_id"}:
                            return self.send_json(200,{"order":orders.change_delivery(owner,**body)})
                        if route=="/api/store/demo-orders/advance" and type(body) is dict and set(body)=={"order_id","action"}:
                            return self.send_json(200,{"order":orders.advance(owner,body["order_id"],body["action"])})
                        if route=="/api/store/demo-orders/return" and type(body) is dict and set(body)=={"order_id","request","sku","quantity","reason"}:
                            return self.send_json(200,{"order":orders.request_return(owner,**body)})
                        if route=="/api/store/demo-orders/return" and type(body) is dict and set(body)=={"order_id","request","lines"}:
                            return self.send_json(200,{"order":orders.request_returns(owner,**body)})
                        if route=="/api/store/demo-orders/exchange" and type(body) is dict and set(body)=={"order_id","request","sku","quantity","reason"}:
                            return self.send_json(200,{"order":orders.request_exchange(owner,**body)})
                        if route=="/api/store/demo-orders/issue" and type(body) is dict and set(body)=={"order_id","request","sku","issue","summary"}:
                            return self.send_json(200,{"order":orders.report_issue(owner,**body)})
                        if route=="/api/store/demo-orders/withdraw-issue" and type(body) is dict and set(body)=={"order_id","issue_id","expected_revision","request_id"}:
                            return self.send_json(200,{"order":receipt_issues.withdraw(orders,owner,**body)})
                        if route in ("/api/store/demo-orders/exchange-handoff", "/api/store/demo-orders/return-handoff"):
                            kind = "return" if route.endswith("/return-handoff") else "exchange"
                            return self.send_json(200,{"order":demo_exchange.record_handoff(orders,owner,body,kind=kind)})
                        if route=="/api/store/demo-orders/withdraw-return" and type(body) is dict and set(body)=={"order_id","return_id"}:
                            return self.send_json(200,{"order":orders.withdraw_return(owner,**body)})
                        raise OrderError("未找到该操作或请求字段有误。")
                    except (SupportError,CommerceError,OrderError) as exc:
                        return self.send_json(exc.status,{"error":str(exc)})

                def do_GET(self):
                    url=urlsplit(self.path)
                    path=url.path
                    if path in (OPERATOR_EXCHANGES,OPERATOR_RETURNS,OPERATOR_ISSUES,OPERATOR_LOGISTICS,OPERATOR_WORKBENCH) or OPERATOR_CLAIM.fullmatch(path) or OPERATOR_ISSUE.fullmatch(path):
                        return self.store_operator_request(url,"GET")
                    if path in ('/', '/shop'):
                        return self.write_response(200,store_page,'text/html; charset=utf-8')
                    if path=='/store.js':
                        return self.write_response(200,store_script,'text/javascript; charset=utf-8')
                    if path=='/store-saved.js':
                        return self.write_response(200,store_saved,'text/javascript; charset=utf-8')
                    if path in compare_assets:
                        return self.write_response(200,*compare_assets[path])
                    picture = PRODUCT_PICTURE.fullmatch(path)
                    if picture:
                        directory, filename = picture.groups()
                        try:
                            payload = (HERE/directory/filename).read_bytes()
                        except FileNotFoundError:
                            return self.send_error(404)
                        return self.write_response(200,payload,'image/webp',cache='private, max-age=3600')
                    if path=='/store-locale.js':
                        return self.write_response(200,locale_script,'text/javascript; charset=utf-8')
                    if path=='/store-motion.js':
                        return self.write_response(200,motion_script,'text/javascript; charset=utf-8')
                    if path=='/store.css':
                        return self.write_response(200,store_style,'text/css; charset=utf-8')
                    if path=='/api/store/catalogue':
                        return self.send_catalogue()
                    if path in ('/api/store/orders','/api/store/orders/detail','/api/store/orders/notifications',
                                '/api/store/demo-orders','/api/store/demo-orders/detail'):
                        return self.demo_orders(path,"GET")
                    if path=='/api/store/demo-accounts':
                        return self.send_json(200,{'accounts': list(demo_ids) if demo_access else [],
                                                   'operator_enabled': '--operator-ui' in sys.argv})
                    if path=='/after-sales':
                        return self.write_response(200,html,'text/html; charset=utf-8')
                    if path=='/after-sales.js':
                        return self.write_response(200,script,'text/javascript; charset=utf-8')
                    if path=='/shopfaq-mascot.webp':
                        return self.write_response(200,mascot,'image/webp')
                    if path=='/field-help.js':
                        return self.write_response(200,field_help,'text/javascript; charset=utf-8')
                    if path=='/api/commerce/field-suggestions':
                        return self.send_json(200,field_suggestions.status())
                    return super().do_GET()

                def do_POST(self):
                    url=urlsplit(self.path)
                    route=url.path
                    if route==OPERATOR_LOGISTICS or OPERATOR_CLAIM.fullmatch(route) or OPERATOR_ISSUE.fullmatch(route):
                        return self.store_operator_request(url,"POST")
                    if route in ("/api/store/availability", "/api/store/compare-unit-prices"):
                        try:
                            body=self.read_json(16384)
                            ids=body.get("ids") if type(body) is dict and set(body)=={"ids"} else None
                            comparing=route=="/api/store/compare-unit-prices"
                            limit=3 if comparing else 100
                            if (type(ids) is not list or not 1 <= len(ids) <= limit or
                                any(type(sku) is not str or sku not in variants for sku in ids) or
                                len(set(ids)) != len(ids)):
                                raise OrderError(f"请提供当前目录中的 1 至 {limit} 个不同规格。")
                            if comparing:
                                return self.send_json(200,comparable_prices(ids,variants,component_evidence,orders is not None))
                            reserved=orders.inventory() if orders else {}
                            stock={sku:max(0,variants[sku]["stock"]-reserved.get(sku,0)) for sku in ids}
                            return self.send_json(200,{"stock":stock})
                        except (SupportError,OrderError) as exc:
                            return self.send_json(exc.status,{"error":str(exc)})
                    if route in ("/api/store/orders/consult", "/api/store/orders/after-sales-quote", "/api/store/orders/advance",
                                 "/api/store/demo-orders", "/api/store/demo-orders/quote", "/api/store/demo-orders/cancel",
                                 "/api/store/demo-orders/delivery", "/api/store/demo-orders/advance", "/api/store/demo-orders/return",
                                 "/api/store/demo-orders/exchange", "/api/store/demo-orders/exchange-handoff", "/api/store/demo-orders/withdraw-return",
                                 "/api/store/demo-orders/return-handoff", "/api/store/demo-orders/consult",
                                 "/api/store/demo-orders/cancel-line", "/api/store/demo-orders/issue", "/api/store/demo-orders/withdraw-issue"):
                        return self.demo_orders(route,"POST")
                    if route=='/api/store/demo-login':
                        if demo_access is None:
                            return self.send_json(404,{'error':'本次启动未启用示例账号。'})
                        if not self.local_origin():
                            return self.send_json(403,{'error':'示例登录仅可从本机店铺页面使用。'})
                        try:
                            body=self.read_json(256)
                            account=body.get('account') if type(body) is dict and set(body)=={'account'} else None
                            if not isinstance(account,str) or account not in demo_ids:
                                return self.send_json(400,{'error':'请选择页面列出的示例账号。'})
                            session=demo_access.issue(demo_ids[account], 30)
                        except (SupportError, CommerceError) as exc:
                            return self.send_json(exc.status,{'error':str(exc)})
                        return self.send_json(200,{'token':session['token']})
                    if route in ("/api/store/consult", "/api/store/proof", "/api/store/check"):
                        try:
                            body=self.read_json(8192)
                            if type(body) is not dict or not {"sku","quantity"} <= body.keys():
                                raise ValueError("请先选择规格和数量。")
                            sku=body.pop("sku")
                            selected_quantity=body.pop("quantity")
                            scope=selection_scope(variants,sku,selected_quantity)
                            if body.keys() & scope.keys():
                                raise ValueError("请使用已选的商品规格。")
                            if route=="/api/store/consult":
                                if variants[sku]["category"]=="药品标签":
                                    raise ValueError("药品仅可核对虚构包装标签字段。")
                                result=product_console.suggest(field_suggestions,store_records,{**body,**scope},
                                                               storefront=True,selected_quantity=selected_quantity)
                                if (result.get("fields") and not result.get("after_sales") and not result.get("variant_proposal")
                                        and not product_console.buying_topics(body["question"])):
                                    handoff=document_handoff(body["question"],variants[sku],sibling_offers[sku],option_labels)
                                    if handoff:
                                        result=dict(mode="clarify",fields=[],**handoff)
                                if result.get("after_sales_service") == "shortage" and sku in packing_lists:
                                    field = packing_lists[sku]
                                    proof = field_proof.proof(store_records,{**scope,"field":field},execute,previous().normalized)
                                    claim = proof["claim"]
                                    if claim["status"] == "answered" and claim["citations"] == [sku]:
                                        result["after_sales_hint"] = (
                                            f"商品清单列明，每份含 {str(claim['value']).rstrip('。')}。"
                                            "请在订单中选择这件商品，登记缺少的物品。")
                                        result["fields"] = [field]
                                        result["recommendation"] = {"basis":"matched","fields":[field]}
                                if fit:=result.pop("fit_size",None):
                                    axis,value=fit["axis"],fit["value"]
                                    attributes=variants[sku]["attributes"]
                                    if axis in attributes and attributes[axis]!=value:
                                        target_attributes={**attributes,axis:value}
                                        target=next((option for option in sibling_offers[sku]
                                                     if option["attributes"]==target_attributes),None)
                                        reserved=orders.inventory() if orders and target else {}
                                        if target and target["stock"]>reserved.get(target["id"],0):
                                            result["offer_switch"]={"sku":target["id"],
                                                                    "question":fit.get("question",body["question"])}
                                        elif target:
                                            key="qualification" if "qualification" in result else "message"
                                            result[key]+="当前颜色的对应尺码暂无库存，可查看其他颜色。"
                                if stock_request:=result.pop("stock_request",None):
                                    if message:=stock_request.get("comparison_message"):
                                        result.update(mode="clarify",message=message)
                                    else:
                                        reserved=orders.inventory() if orders else {}
                                        options=product_console.stock_options.available(
                                            stock_request,variants[sku],sibling_offers[sku],reserved,selected_quantity,
                                            priced=orders is not None)
                                        if message:=options.get("price_scope_message"):
                                            result.update(mode="clarify",message=message)
                                        else:
                                            result["stock_options"]=options
                                            if stock_request.get("price_filter"):
                                                result["message"]=product_console.stock_options.comparison_message(options)
                                                if options.get("price_filter"):
                                                    turn=result["catalogue_context"]["stock_turn"]
                                                    turn["price_filter"]=options["price_filter"]
                                                    if stock_request.get("comparison_unit"):
                                                        turn["comparison_unit"]=stock_request["comparison_unit"]
                                            elif stock_request.get("removed_price_filter"):
                                                result["message"]=("已取消价格上限，以下是符合库存要求的备选。"
                                                                   if options["choices"] else
                                                                   "已取消价格上限，当前仍没有符合库存要求的备选。")
                                            elif stock_request.get("price_followup"):
                                                result["message"]=("请先选择想核对的备选规格，再查看它的价格。"
                                                                   if options["choices"] else
                                                                   "按刚才的数量暂无有货备选。可以减少数量再查。")
                                            elif stock_request.get("quote_options"):
                                                if not options["choices"]:
                                                    result["message"]="暂无符合所问数量的有货备选。"
                                                elif stock_request.get("quote_needs_quantity"):
                                                    result["message"]="请告诉我每个规格要核对的件数，我再算商品小计。"
                                if topics:=result.pop("buying_topics",None):
                                    offer=variants[sku]
                                    question=result.pop("buying_request")
                                    mixed=bool(result.get("questions") or result.get("calculation") or result.get("stock_options"))
                                    quantity_resume=result.pop("quantity_resume",False)
                                    purchase_question=question if mixed or quantity_resume else body["question"]
                                    selection_question=net_measure_price.without_rate_label(question)
                                    if "budget" in topics:
                                        selection_question=product_console.shopper_budget.purchase_scope_text(selection_question)
                                    if net_measure_price.requested_units(purchase_question):
                                        parts=re.split(r"[，,。；;？！?]",net_measure_price.without_rate_label(purchase_question))
                                        changes=[part for part in parts if re.search(r"换(?:成|到|为|买|(?=\s*\d))|改(?:成|为|买)|切换",part)]
                                        if changes:
                                            selection_question=" ".join(changes)+" 的价格"
                                    targets,pair=product_console.buying_offer_targets(
                                        selection_question,offer,sibling_offers[sku],option_labels)
                                    sizes=requested_size_offers(purchase_question,sibling_offers[sku]) if "price" in topics else None
                                    if sizes is not None and not pair:
                                        if targets is not None:
                                            targets=[target for target in targets if target in sizes]
                                        elif sku not in sizes:
                                            targets=sizes
                                    if targets is not None:
                                        result.pop("buying_first",None)
                                        message="请先切换到你提到的规格，再核对它的选购信息。"
                                        if pair and set(topics)<={"price","stock"}:
                                            message="已找到你提到的两个规格，可在对比页查看各自价格与库存。"
                                            result["offer_compare"]=pair
                                        elif len(targets)==1:
                                            result["offer_switch"]={"sku":targets[0],"question":question}
                                        elif product_console.BUYING_SCOPE_SET.search(question):
                                            message="请说出要核对的两个具体规格，或先选定其中一个再查。"
                                        elif not targets:
                                            message="当前商品没有找到匹配的规格，请核对商品页列出的可选规格。"
                                        result.update(mode="clarify",message=message)
                                    else:
                                        buying={"sku":sku}
                                        if "budget" in topics:
                                            budget_stock=max(0,offer["stock"]-(orders.inventory().get(sku,0) if orders else 0))
                                            budget_price=offer["price_cents"] if orders else None
                                            budget_result=product_console.shopper_budget.calculate(
                                                offer,question,budget_price,budget_stock,component_evidence.get(sku),selected_quantity)
                                            if "budget" in budget_result:
                                                buying.update(budget_result,stock=budget_stock,unit_price_cents=budget_price)
                                            else:
                                                result.update(mode="clarify",message=budget_result["message"])
                                        pack_scope=(price_scope(offer,purchase_question,evidence=component_evidence.get(sku),
                                                                price_cents=offer["price_cents"] if orders else None)
                                                    if "price" in topics else None)
                                        if pack_scope and "message" in pack_scope:
                                            result.update(mode="clarify",message=pack_scope["message"])
                                            topics=[topic for topic in topics if topic!="price"]
                                        elif pack_scope and "qualification" in pack_scope:
                                            result.update(mode="directory",qualification=pack_scope["qualification"],brand_reference=True)
                                            topics=[topic for topic in topics if topic!="price"]
                                        quote_quantity,needs_quantity=(product_console.shopper_quote.quote_quantity(
                                            question, product_console.buying_topics, selected_quantity)
                                            if "price" in topics else (None,False))
                                        if pack_scope and "quantity" in pack_scope:
                                            quote_quantity,needs_quantity=pack_scope["quantity"],False
                                        if "stock" in topics or quote_quantity is not None:
                                            reserved=orders.inventory() if orders else {}
                                            buying["stock"]=max(0,offer["stock"]-reserved.get(sku,0))
                                            if "stock" in topics:
                                                requested=product_console.shopper_quote.stock_quantity(question,product_console.buying_topics)
                                                if requested:
                                                    buying["stock_request_quantity"]=requested
                                        if "price" in topics:
                                            buying["unit_price_cents"]=offer["price_cents"] if orders else None
                                            if needs_quantity:
                                                buying["quote_needs_quantity"]=True
                                            if quote_quantity is not None and buying["unit_price_cents"] is not None:
                                                buying.update(quote_quantity=quote_quantity,
                                                              subtotal_cents=buying["unit_price_cents"]*quote_quantity)
                                            if confirmed := product_console.shopper_quote.confirm_price(question,buying):
                                                result["qualification"]=confirmed
                                        for topic in ("delivery","dispatch_origin","invoice","promotion","payment"):
                                            if topic in topics:
                                                buying[topic]=True
                                        if len(buying)>1:
                                            result["buying"]=buying
                                        context=result.get("catalogue_context")
                                        if context and not result.get("model_preparing"):
                                            if quantity_memo:=product_console.shopper_quote.mixed_quantity_memo(
                                                    sku,body["question"],purchase_question,topics,buying,result.get("questions",[])):
                                                context["quantity_turn"]=quantity_memo
                                        if ("budget" in buying and set(topics)<={"budget","stock"} and
                                                result.get("catalogue_context") and not (result.get("questions") or result.get("calculation"))):
                                            budget=buying["budget"]
                                            memo={"sku":sku,"question":body["question"],"topic":"budget",
                                                  "budget_cents":budget["budget_cents"]}
                                            for key in ("requested_quantity","total_budget_cents","reserved_cents"):
                                                if key in budget:
                                                    memo[key]=budget[key]
                                            result["catalogue_context"]["buying_turn"]=memo
                                        if (len(topics)==1 and topics[0] in ("stock","price") and
                                                (topics[0]=="stock" or buying.get("unit_price_cents") is not None) and
                                                result["mode"]=="buying" and result.get("catalogue_context")
                                                and not (result.get("questions") or result.get("calculation"))):
                                            result["catalogue_context"]["buying_turn"]={
                                                "sku":sku,"question":body["question"],"topic":topics[0]}
                                field_proof.finish_consultation(store_records,scope,sku,body["question"],result,
                                                               execute,previous().normalized)
                            elif route=="/api/store/check":
                                result=product_console.calculate(store_records,scope,body,execute)
                            else:
                                result=field_proof.proof(store_records,{**body,**scope},execute,previous().normalized)
                        except SupportError as exc:
                            return self.send_json(exc.status,{"error":str(exc)})
                        except ValueError as exc:
                            return self.send_json(400,{"error":str(exc)})
                        return self.send_json(200,result)
                    if route=='/api/commerce/comparison-details':
                        try:
                            request=self.read_json(16384)
                            if type(request) is not dict or set(request)!={'jobs'}:
                                raise ValueError("请提交需要核对的项目。")
                            claims=execute(store_records,request['jobs'],explain=True)
                        except SupportError as exc:
                            return self.send_json(exc.status,{'error':str(exc)})
                        except ValueError as exc:
                            return self.send_json(400,{'error':str(exc)})
                        return self.send_json(200,{'claims':claims})
                    if route=='/api/commerce/field-proof':
                        try:
                            proof=field_proof.proof(store_records,self.read_json(4096),execute,previous().normalized)
                        except SupportError as exc:
                            return self.send_json(exc.status,{'error':str(exc)})
                        except ValueError as exc:
                            return self.send_json(400,{'error':str(exc)})
                        return self.send_json(200,proof)
                    if route!='/api/commerce/field-suggestions':
                        return super().do_POST()
                    try:
                        answer=product_console.suggest(field_suggestions,store_records,self.read_json(8192))
                    except SupportError as exc:
                        return self.send_json(exc.status,{'error':str(exc)})
                    except ValueError as exc:
                        return self.send_json(400,{'error':str(exc)})
                    return self.send_json(200,answer)
            return original_http(address,StoreHandler)

        server.ThreadingHTTPServer=dispatch
        try:
            field_suggestions.prepare()
            with original_enable(server,site,finalize):
                serve=server.serve

                def serve_with_operator_catalogue(*args, **kwargs):
                    nonlocal initial_orders, initial_delivery
                    commerce=signature(base_serve).bind(*args,**kwargs).arguments.get("commerce")
                    if commerce is not None:
                        commerce.operator_storefront=operator_storefront
                        if orders is not None:
                            initial_delivery=InitialLogistics(commerce.catalog,orders)
                            commerce.catalog=initial_delivery
                            commerce.claims.catalog=initial_delivery
                        initial_orders=InitialStoreOrders(commerce,consultation_docs)
                    return serve(*args,**kwargs)

                server.serve=serve_with_operator_catalogue
                yield
        finally:
            server.ThreadingHTTPServer=original_http

    web_overlay.enable=enable
    web_overlay.assets=assets


if __name__=='__main__':
    if os.environ.get('SHOPFAQ_DEMO_ACCESS_DB'):
        from http.server import ThreadingHTTPServer
        # Size the queue before binding so Windows accepts bursts during checkout retries.
        ThreadingHTTPServer.request_queue_size=max(ThreadingHTTPServer.request_queue_size,64)
    install()
    runpy.run_path(str(WORK/'v166-runtime/host.py'),run_name='__main__')
