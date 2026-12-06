"""Return the live claim and its published fields from one catalogue snapshot."""


def proof(catalogue, selector, execute, normalize):
    required={"product","condition","field"}
    if (type(selector) is not dict or not required<=selector.keys()<=required|{"source"}
            or any(type(value) is not str or not 1<=len(value.strip())<=120 for value in selector.values())):
        raise ValueError("请选择商品、工况和可核对字段。")
    jobs=[dict(key="field",op="read",inputs=[[selector]])]
    if "source" in selector:
        all_sources={name:selector[name] for name in required}
        jobs.append(dict(key="all_sources",op="read",inputs=[[all_sources]]))
    claim,*others=execute(catalogue,jobs)
    field=selector["field"]
    documents={doc["id"]:doc for doc in catalogue if doc["status"]=="active"
               and doc["product"]==selector["product"] and doc["condition"]==selector["condition"]
               and field in doc["fields"]}

    def records(refs):
        if any(ref not in documents for ref in refs):
            raise ValueError("原件范围已变化，请重新核对。")
        result=[]
        for ref in refs:
            doc=documents[ref]
            datum=doc["fields"][field]
            result.append(dict(id=ref,title=doc["title"],source=doc["source"],
                               value=datum["value"],unit=datum["unit"],
                               display_unit=datum.get("display_unit")))
        return result

    difference=bool(others and claim["status"]=="answered" and others[0]["status"]=="conflict")
    comparison=[]
    if difference:
        selected_values={normalize(documents[ref]["fields"][field]) for ref in claim["citations"]}
        comparison=records([ref for ref in others[0]["citations"]
                            if normalize(documents[ref]["fields"][field]) not in selected_values])
    return dict(claim=claim,scope=selector,evidence=records(claim["citations"]),
                other_sources_conflict=difference,comparison=comparison)


def finish_consultation(catalogue, scope, sku, question, result, execute, normalize):
    """Resolve an attribution request and retain the last unambiguous field in this SKU."""
    context=result.get("catalogue_context")
    if not context or result.get("model_preparing"):
        return
    source=context["source"]
    if field:=result.pop("field_source_request",None):
        selector=dict(scope,field=field,**({"source":source} if source else {}))
        read=proof(catalogue,selector,execute,normalize)
        status=read["claim"]["status"]
        if status not in ("answered","conflict") or not read["evidence"]:
            result.update(mode="clarify",message=f"当前规格的「{field}」没有可核对的来源。")
            return
        titles="、".join(dict.fromkeys(f"《{record['title']}》" for record in read["evidence"]))
        message=f"当前规格的「{field}」可在{titles}核对。"
        if status=="conflict" or read["other_sources_conflict"]:
            message+="现行资料记载有差异，点选该项可查看原始记录。"
        result.update(message=message,recommendation={"basis":"history","fields":[field]})
    recommendation=result.get("recommendation",{})
    fields=recommendation.get("fields",[])
    if (len(fields)==1 and recommendation.get("basis") in {"model","matched","history"}
            and not any(result.get(key) for key in ("questions","measurement_choices","after_sales","buying",
                                                     "buying_topics","stock_options","offer_switch","calculation"))):
        context["field_turn"]={"sku":sku,"question":question,"source":source,"field":fields[0]}
