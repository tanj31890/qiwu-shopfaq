"""Recompute the CPU field scores in Figure 1 using the packaged v169 ranker."""
import json
import re
import sys
from pathlib import Path

out = Path(__file__).resolve().parent
repo = out.parents[1]
app = repo / "商城系统"
sys.path[:0] = [str(app / "work" / x) for x in ("v169-model", "v169-recovery")]
import field_suggestions as fs
import purchased_answers as purchase

def attention_labels(tokenizer, query, card, q_groups, f_groups):
    tokens = tokenizer(query, card, return_offsets_mapping=True)
    offsets = tokens["offset_mapping"]
    def excerpts(text, groups):
        return [text[offsets[group[0]][0]:offsets[group[-1]][1]] for group in groups]
    return {"query": excerpts(query, q_groups), "card": excerpts(card, f_groups)}

def main():
    case = json.loads((repo / "训练与实验/验收证据/模型/purchased-model-results.json").read_text("utf-8"))["runs"]["tuned"]["rows"][0]
    fields = sorted(case["response"]["product_fields"])
    question = case["case"]["question"].strip(" 。?？!！")
    roles = {f: purchase.ROLES[f] for f in fields}
    edition = "原味标准盒"
    base = app / "models/bge-reranker-v2-m3"
    pins = fs.verify_base(base)
    weights = app / "work/v169-targeted-panel/selected.pt"
    packet = dict(case=case["case"]["id"], fields=fields, question=question, edition=edition,
                  adapter_sha256=fs.digest(weights))
    from transformers import AutoTokenizer
    tokenizer = AutoTokenizer.from_pretrained(base, local_files_only=True)
    query, cards = fs.model_inputs(fields, edition, question, roles=roles)
    sequences = tokenizer([query] * len(cards), cards, padding=True, max_length=256,
                          pad_to_multiple_of=8, truncation="longest_first")
    packet["segments"] = []
    for i, mask in enumerate(sequences["attention_mask"]):
        groups = sequences.sequence_ids(i)
        packet["segments"].append(["pad" if not kept else ("special" if g is None else ("q" if g == 0 else "card"))
                                   for g, kept in zip(groups, mask)])
    import torch
    import field_support
    trials = json.loads((repo / "训练与实验/验收证据/模型/purchased-model-results.json").read_text("utf-8"))["runs"]["tuned"]["rows"]
    trials = [r for r in trials if r["case"]["order"] == case["case"]["order"] and r["case"]["line"] == case["case"]["line"]]
    support = field_support.load(packet["adapter_sha256"])
    packet["support_threshold"] = support["threshold"]
    packet["same_line"] = {}
    for tag, adapter in [("base", None), ("tuned", weights)]:
        scorer = fs.offline_scorer(base, pins, adapter)
        for row in trials:
            c, answer = row["case"], row["response"]["product_answer"]
            trial = packet["same_line"].setdefault(c["id"], dict(question=c["question"], field=answer["field"], method=answer["method"]))
            if answer["method"] == "direct":
                continue
            q = c["question"].strip(" 。?？!！")
            values = scorer(fields, edition, q, roles=roles)
            trial[tag] = values
            if tag == "tuned":
                ranking = sorted(zip(values, fields), key=lambda x: (-x[0], x[1]))
                features = field_support.features(q, ranking, roles)
                params = support["parameters"]
                trial["support_score"] = field_support.confidence(params, features)
                trial["support_terms"] = [w * (v - mu) / sd for w, v, mu, sd in
                                          zip(params["weights"][1:], features, params["mu"], params["sd"], strict=True)]
                trial["support_bias"] = params["weights"][0]
        packet[tag] = packet["same_line"][case["case"]["id"]][tag]
        del scorer
    # Last-layer question-to-field attention for the selected pair. Each cell is
    # the mean over heads/query tokens of the probability mass on one field bin.
    from transformers import AutoModelForSequenceClassification
    import numpy as np
    backbone = AutoModelForSequenceClassification.from_pretrained(
        base, local_files_only=True, use_safetensors=True, attn_implementation="eager")
    ranker = fs.attach_adapter(backbone, pins, weights).cpu().eval()
    selected = fields.index(case["response"]["product_answer"]["field"])
    inputs = tokenizer([query], [cards[selected]], padding=True, pad_to_multiple_of=8,
                       truncation="longest_first", max_length=256, return_tensors="pt")
    sides = inputs.sequence_ids(0)
    q_groups = np.array_split([i for i, v in enumerate(sides) if v == 0], 6)
    f_groups = np.array_split([i for i, v in enumerate(sides) if v == 1], 8)
    packet["attention_labels"] = attention_labels(tokenizer, query, cards[selected], q_groups, f_groups)
    packet["field_roles"] = {name: list(roles[name]) for name in fields}
    block = backbone.roberta.encoder.layer[-1]
    snapshots = {}
    def capture(name):
        def hook(module, args, result):
            snapshots[name] = result[0, 0].detach().cpu().float()
        return hook
    hooks = [module.register_forward_hook(capture(name)) for name, module in (
        ("context", block.attention.output.dense),
        ("norm1", block.attention.output.LayerNorm),
        ("pre", block.intermediate.dense),
        ("post", block.intermediate),
        ("contract", block.output.dense),
        ("norm2", block.output.LayerNorm))]
    def joined_heads(module, args):
        snapshots["concat"] = args[0][0, 0].detach().cpu().float()
    hooks.append(block.attention.output.dense.register_forward_pre_hook(joined_heads))
    def capture_values(module, args, result):
        snapshots["values"] = result[0].detach().cpu().float()
    def capture_residual(module, args):
        snapshots["residual"] = args[0][0, 0].detach().cpu().float()
    def capture_token_rows(module, args, result):
        snapshots["token_rows"] = result[0, :4, :12].detach().cpu().float()
    hooks.append(block.output.LayerNorm.register_forward_hook(capture_token_rows))
    hooks.append(block.attention.self.value.register_forward_hook(capture_values))
    hooks.extend(module.register_forward_hook(capture(name)) for name,module in
                 [('query_cls',block.attention.self.query),('key_cls',block.attention.self.key)])
    hooks.append(block.register_forward_pre_hook(capture_residual))
    with torch.inference_mode():
        try:
            observation = ranker(**inputs, output_attentions=True)
        finally:
            for hook in hooks:
                hook.remove()
        assert torch.allclose(torch.nn.functional.gelu(snapshots["pre"]),snapshots["post"],atol=1e-5)
        assert torch.allclose(block.attention.output.LayerNorm(snapshots["residual"]+snapshots["context"]),
                              snapshots["norm1"],atol=2e-5)
        assert torch.allclose(block.output.LayerNorm(snapshots["contract"]+snapshots["norm1"]),
                              snapshots["norm2"],atol=2e-5)
        head = backbone.classifier.modules_to_save["default"]
        readout = head.out_proj(torch.tanh(head.dense(snapshots["norm2"])))
        assert torch.allclose(readout.flatten(),observation.logits.flatten(),atol=2e-5)
        # Rebuild both frozen and low-rank branches for the actual first token,
        # including the backbone bias and the adapter's own forward scaling.
        packet["lora_projection"] = {}
        for name,output in [("query",snapshots["query_cls"]),("value",snapshots["values"][0])]:
            layer=getattr(block.attention.self,name)
            a=layer.lora_A["default"]; b=layer.lora_B["default"]
            scale=layer.scaling["default"]; x=snapshots["residual"]
            compressed=a(x); base_value=layer.base_layer(x)
            delta=scale*b(compressed)
            assert compressed.numel()==b.in_features==a.out_features
            assert torch.allclose(base_value+delta,output,atol=2e-5)
            packet["lora_projection"][name]=dict(input=x.numel(),rank=compressed.numel(),
                output=output.numel(),scale=scale)
    head_values = snapshots["concat"].reshape(backbone.config.num_attention_heads, -1)
    bins = np.linspace(min(snapshots["pre"].min().item(),snapshots["post"].min().item()),
                       max(snapshots["pre"].max().item(),snapshots["post"].max().item()), 81)
    packet["cls_slices"] = {"bin_edges":bins.tolist()}
    for name,vector in [('query_cls',snapshots['query_cls']),('key_cls',snapshots['key_cls']),
                        ('value_cls',snapshots['values'][0])]:
        packet["cls_slices"][name]=vector[:12].tolist()
    # Keep matching channel slices for the selected token and the two stages of the readout.
    # The score itself is always computed from all channels.
    with torch.inference_mode():
        dense = head.dense(snapshots["norm2"])
        activated = torch.tanh(dense)
        products = activated * head.out_proj.weight[0]
        assert torch.allclose(products.sum()+head.out_proj.bias[0],readout.squeeze(),atol=2e-5)
        assert torch.equal(snapshots["token_rows"][0],snapshots["norm2"][:12])
        packet["readout"] = dict(token_rows=snapshots["token_rows"].tolist(),
                                 dense=dense[:12].tolist(),activated=activated[:12].tolist(),
                                 dot_groups=[float(v.sum()) for v in products.chunk(8)],
                                 bias=float(head.out_proj.bias[0]))
        original = dict(backbone.classifier.original_module.named_parameters())
        packet["readout"]["head_rms_update"] = {
            name: float((param-original[name]).square().mean().sqrt())
            for name,param in head.named_parameters()
        }
        # Three actual output channels show the observed operating range of tanh.
        ids=[int(dense.argmin()),int(dense.argsort()[len(dense)//2]),int(dense.argmax())]
        highest=int(dense.argmax())
        parts=head.dense.weight[highest]*snapshots["norm2"]
        terms=[float(head.dense.bias[highest]),float(parts[parts>0].sum()),float(parts[parts<0].sum())]
        assert np.isclose(sum(terms),float(dense[highest]),atol=2e-5)
        packet["readout"]["transfer"] = dict(channels=ids,u=dense[ids].tolist(),
                                             v=activated[ids].tolist(),max_terms=terms)
    for name in ("pre","post"):
        counts = np.histogram(snapshots[name].numpy(),bins)[0]
        assert counts.sum() == backbone.config.intermediate_size
        packet["cls_slices"][name] = counts.tolist()
    packet["cls_slices"]["heads"] = head_values[:, :16].tolist()
    # Fixed input/output channels expose an actual submatrix of the output projection.
    # Validate the full affine map separately from its three-channel illustration.
    proj = block.attention.output.dense
    head_count, head_dim = head_values.shape
    shown = [0, (head_count // 2 - 1) * head_dim, (head_count - 1) * head_dim]
    packet["cls_slices"]["output_weights"] = proj.weight[:3, shown].detach().cpu().tolist()
    with torch.inference_mode():
        assert torch.allclose(proj(snapshots["concat"]),snapshots["context"],atol=2e-5)
    assert abs(observation.logits.item() - packet["tuned"][selected]) < 0.002
    matrix = observation.attentions[-1][0].mean(dim=0).numpy()
    # The overview bins show sequence geometry. For the legible detail view,
    # regroup original tokens at the customer phrase and document-section boundaries.
    encoded = tokenizer(query,cards[selected],return_offsets_mapping=True)
    actual = inputs["input_ids"][0, :len(encoded["input_ids"])].tolist()
    assert actual == encoded["input_ids"]
    phrases = ["这款饼干","是拿哪些东西","做出来的"]
    prefix = query.removesuffix("".join(phrases))
    assert prefix != query
    doc_sections = re.findall(r"[^。]+。?",cards[selected])
    def partition(parts, side):
        ends = np.cumsum([len(part) for part in parts])
        starts = np.r_[0,ends[:-1]]
        groups = [[] for _ in parts]
        for i,(a,b) in enumerate(encoded["offset_mapping"]):
            if sides[i] == side:
                overlaps = np.minimum(ends,b)-np.maximum(starts,a)
                assert overlaps.max()>0
                groups[int(overlaps.argmax())].append(i)
        assert all(groups)
        return groups
    q_spans=partition([prefix,*phrases],0)[1:]
    k_spans=partition(doc_sections,1)
    assert "".join(doc_sections)==cards[selected]
    phrase_weights=np.asarray([[matrix[np.ix_(q,k)].mean() for q in q_spans] for k in k_spans])
    key_indices=np.concatenate(k_spans)
    for j,q in enumerate(q_spans):
        assert np.isclose(phrase_weights[:,j] @ np.array(list(map(len,k_spans))),
                          matrix[np.ix_(q,key_indices)].sum(axis=1).mean(),rtol=1e-5)
    packet["phrase_attention"]={"query":phrases,"sections":doc_sections,"mean_per_token":phrase_weights.tolist()}
    packet["selected_q_card_attention"] = [
        [float(matrix[np.ix_(q_idx, f_idx)].sum(axis=1).mean()) for f_idx in f_groups]
        for q_idx in q_groups]
    valid = [i for i, keep in enumerate(inputs["attention_mask"][0].tolist()) if keep]
    groups = sorted([*q_groups, *f_groups, *([i] for i in valid if sides[i] is None)],
                    key=lambda indices: indices[0])
    block_attention = np.array([[matrix[np.ix_(q_idx, k_idx)].sum(axis=1).mean()
                                 for k_idx in groups] for q_idx in groups])
    assert np.allclose(block_attention.sum(axis=1), 1, atol=1e-5)
    packet["attention_groups"] = [sides[g[0]] for g in groups]
    packet["attention_blocks"] = block_attention.tolist()
    per_head = observation.attentions[-1][0].numpy()
    # Recover every CLS output channel from the actual value projection and weights.
    values = snapshots["values"].reshape(-1,head_count,head_dim).numpy()
    weighted = per_head[:,0,:,None] * values.transpose(1,0,2)
    assert np.allclose(weighted.sum(axis=1),head_values.numpy(),atol=2e-5)
    # Tokens are partitioned as in the attention view. Display a common channel
    # across heads, fixed in advance as the first channel of the output projection slice.
    contributions = np.stack([weighted[:,indices,0].sum(axis=1) for indices in groups],axis=1)
    assert np.allclose(contributions.sum(axis=1),head_values[:,0].numpy(),atol=2e-5)
    packet["cls_slices"]["value_contributions"] = contributions.tolist()
    packet["attention_per_head"] = np.stack([
        np.stack([per_head[:, q_idx][:, :, k_idx].sum(axis=2).mean(axis=1)
                  for k_idx in groups],axis=1) for q_idx in groups],axis=1).tolist()
    assert np.allclose(np.mean(packet["attention_per_head"],axis=0), block_attention)
    layer_count = backbone.config.num_hidden_layers
    del ranker, backbone, observation
    # ||BA||_F from two rank-by-rank Gram matrices; avoids materialising a 1024² projection.
    state = torch.load(weights, map_location="cpu", weights_only=True)["model"]
    packet["delta_frobenius"] = {}
    for role in ("query", "value"):
        norms = []
        for layer in range(layer_count):
            suffix = f"layer.{layer}.attention.self.{role}.lora_A.weight"
            key, = (k for k in state if k.endswith(suffix))
            low = state[key].double()
            high = state[key.replace("lora_A", "lora_B")].double()
            scale=packet["lora_projection"][role]["scale"]
            norms.append(scale * torch.sqrt(((high.T @ high) * (low @ low.T)).sum()).item())
        packet["delta_frobenius"][role] = norms
    (out / "P01-字段分数.json").write_text(json.dumps(packet, ensure_ascii=False, indent=2), "utf-8")

if __name__ == "__main__":
    main()
