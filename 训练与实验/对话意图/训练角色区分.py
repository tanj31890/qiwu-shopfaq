"""Fit speaker contrasts while retaining how the dialogue head handles other questions."""
import argparse
import json
from pathlib import Path

import torch
from transformers import AutoModel, AutoTokenizer


HERE = Path(__file__).resolve().parent
PAIRS = [
    ("我刚才的原话是什么", "你刚才的原话是什么"),
    ("我那句话的原话是什么", "你那句话的原话是什么"),
    ("请引用我刚才的原话", "请引用你刚才的原话"),
    ("我刚刚的原话是啥", "您刚刚的原话是啥"),
    ("我的上一句原文是什么", "你的上一句原文是什么"),
    ("我刚才的话原样说一次", "你刚才的话原样说一次"),
    ("你接收的上一句我写的字请复读", "我接收的上一句你写的字请复读"),
    ("你刚收到我发出的哪句话，照着读一遍", "我刚收到你回的哪句话，照着读一遍"),
    ("上一轮我的原话能看一下吗", "上一轮你的原话能看一下吗"),
    ("我前一轮具体怎么问的", "你前一轮具体怎么回复的"),
    ("我上一条留的是什么话", "你上一条回的是什么话"),
    ("上一轮顾客的原文保留了吗", "上一轮客服的原文保留了吗"),
    ("把我上一条问的那句再贴一次", "把你上一条答的那句再贴一次"),
    ("我先前输入的那句话原文给我", "你先前显示给我的回复原文给我"),
    ("请逐字显示刚才我说的话", "请逐字显示刚才你说的话"),
    ("刚刚那一轮我的发言能照录吗", "刚刚那一轮你的答复能照录吗"),
    ("刚才我说的那句可否原样贴出", "刚才你答的那句可否原样贴出"),
    ("麻烦回看我刚提的问题原文", "麻烦回看你刚给我的回答原文"),
]
BUSINESS = [
    "你上一轮提到的退货截止时间再查一下",
    "把商品标签上那句洗护要求原样读给我",
    "客服工单里商家答复的换货单号是什么",
    "我上条的付款金额请按订单重新核对",
]
ANCHOR = [
    ("recent", "请把上一条我发给你的话原样念一遍"),
    ("assistant", "请把上一条你发给我的话原样念一遍"),
]


def fit(base, config):
    torch.set_num_threads(2)
    labels = config["labels"]
    original = [(label, q) for label in labels for q in config["training_rows"][label]]
    extra = [(label, q) for pair in PAIRS for label, q in zip(("recent", "assistant"), pair)]
    extra.extend(("business", q) for q in BUSINESS)
    rows = original + extra
    if len({q for _, q in rows}) != len(rows):
        raise ValueError("Training rows must have distinct text")

    tokenizer = AutoTokenizer.from_pretrained(base, local_files_only=True)
    encoder = AutoModel.from_pretrained(base, local_files_only=True, use_safetensors=True).eval()
    with torch.no_grad():
        vectors = torch.cat([
            torch.nn.functional.normalize(encoder(**tokenizer([q for _, q in rows[i:i + 16]], padding=True,
                truncation=True, max_length=112, return_tensors="pt")).last_hidden_state[:, 0], dim=-1)
            for i in range(0, len(rows), 16)
        ])
    features = (vectors - torch.tensor(config["center"])) * config["scale"]
    original_weight = torch.tensor(config["weight"])
    original_bias = torch.tensor(config["bias"])
    reference = features[:len(original)] @ original_weight.T + original_bias
    target = torch.tensor([labels.index(label) for label, _ in extra])
    anchors = [original.index(row) for row in ANCHOR]
    head = torch.nn.Linear(features.shape[1], len(labels))
    with torch.no_grad():
        head.weight.copy_(original_weight)
        head.bias.copy_(original_bias)
    optimizer = torch.optim.LBFGS(head.parameters(), max_iter=150, line_search_fn="strong_wolfe")

    def loss():
        optimizer.zero_grad()
        logits = head(features)
        objective = torch.nn.functional.cross_entropy(logits[len(original):], target)
        objective += 3 * (logits[:len(original)] - reference).square().mean()
        objective += 0.75 * (logits[anchors] - reference[anchors]).square().mean()
        objective += 0.22 * ((head.weight - original_weight).square().sum()
                             + (head.bias - original_bias).square().sum())
        objective.backward()
        return objective

    optimizer.step(loss)
    for label, question in extra:
        config["training_rows"][label].append(question)
    config["weight"] = head.weight.detach().tolist()
    config["bias"] = head.bias.detach().tolist()
    return config


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    base = HERE.parents[1] / "商城系统/models/bge-small-zh-dialogue"
    config = json.loads((HERE / "角色训练起点.json").read_bytes())
    with args.output.open("x", encoding="utf-8", newline="\n") as output:
        json.dump(fit(base, config), output, ensure_ascii=False, separators=(",", ":"))
        output.write("\n")


if __name__ == "__main__":
    main()
