"""A shop product card cannot establish the observed contents of a customer's own article."""
from authority_route import PUBLIC,SECRET,SIGNED,ORDER_REFERENCE,requests,replacement
from product_guidance import norm


def resolve(commerce,route,payload,ordinary):
    if route not in ('/api/chat','/api/commerce/knowledge') or 'variant' in payload:
        return ordinary
    if any(k not in ('as_of','pending','public_product_id') and v is not None for k,v in payload.get('context',{}).items()):
        return ordinary
    messages=payload['messages'] if route=='/api/chat' else [*payload.get('history',[]),dict(role='user',content=payload['question'])]
    if not messages or messages[-1]['role']!='user' or any(m['role'] not in ('assistant','user') for m in messages):
        return ordinary
    turns=[m['content'] for m in messages if m['role']=='user']
    if any(SECRET.search(t) or SIGNED.search(t) or ORDER_REFERENCE.search(t) for t in turns):
        return ordinary
    asks=requests(turns)
    physical=[q for q in asks if q.authority in ('physical_measure','physical_contents')]
    document=[q for q in asks if q.authority is None and PUBLIC.search(q.text)]
    if len(physical)!=1 or len(document)>1 or len(asks)!=len(physical)+len(document):
        return ordinary

    # The previous source router already handled well-aligned subquestions.
    # Intercept only a single ordinary *shop catalogue* specs answer. Every
    # citation must identify a current merchant product in the actual store.
    # A policy, a signed order, or a manufacturer source is never substituted.
    parts=ordinary.get('parts') or [ordinary]
    if len(parts)!=1:
        return ordinary
    card=parts[0]
    refs=card.get('citations',[])
    if (card.get('topic')!='specs' or card.get('action')!='answer' or not refs
            or card.get('order') or card.get('handoff') or card.get('source') or card.get('next_action')
            or not all(c.get('version')=='catalog' and c.get('id') in commerce.public_shop.products for c in refs)):
        return ordinary
    result=[]
    for ask in asks:
        if ask.authority:
            part=replacement(ask.authority)
        else:
            catalogue=commerce.public_catalog
            named=bool(payload.get('page_selection') or payload.get('product_id') or payload.get('context',{}).get('public_product_id')
                       or any(catalogue._dialogue_mentions(norm(t)) for t in [*turns[:-1],ask.text]))
            part=catalogue._reply('clarify',
                '请说明要核对的厂商资料条目或具体规格字段。' if named else '请确认要查询厂商规格的具体商品型号。',
                missing=['field' if named else 'product_id'])
        result.append(dict(part,span=dict(start=ask.start,end=ask.end)))
    reply=commerce._public_catalogue_response(dict(parts=result,facts={}))
    if document:
        reply['next_actions'].append(dict(kind='new_public_inquiry',label='另开厂商资料，选择商品',text='请选择要查厂商资料的商品。'))
    if route=='/api/commerce/knowledge':
        reply.update(decision='multi_scope' if document else 'physical_item',strategy='rules')
    return reply
