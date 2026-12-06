"""在随包的中文编码器上重建售后问句的五类意图分类头。"""
import argparse
import json
from pathlib import Path

import torch
from transformers import AutoModel, AutoTokenizer


def fit(base, spec):
    torch.set_num_threads(4)
    tokenizer = AutoTokenizer.from_pretrained(base, local_files_only=True, trust_remote_code=False)
    encoder = AutoModel.from_pretrained(base, local_files_only=True, use_safetensors=True,
                                        trust_remote_code=False).eval()

    @torch.inference_mode()
    def encode(lines):
        tokens = tokenizer(lines, padding=True, truncation=True, max_length=112, return_tensors="pt")
        cls = encoder(**tokens).last_hidden_state[:, 0]
        return torch.nn.functional.normalize(cls, dim=-1)

    labels = spec["labels"]
    rows = spec["training_rows"]
    vectors = torch.cat([encode(rows[label]) for label in labels]).clone()
    targets = torch.tensor([i for i, label in enumerate(labels) for _ in rows[label]])
    center = vectors.mean(0)
    features = (vectors - center) * spec["scale"]
    weights = torch.zeros(len(labels), features.shape[1], requires_grad=True)
    bias = torch.zeros(len(labels), requires_grad=True)
    balance = targets.numel() / len(labels) / targets.bincount()
    optimizer = torch.optim.LBFGS([weights, bias], max_iter=100, line_search_fn="strong_wolfe")

    def loss():
        optimizer.zero_grad()
        error = torch.nn.functional.cross_entropy(features @ weights.T + bias, targets, weight=balance)
        objective = error + .009 * weights.square().sum()
        objective.backward()
        return objective

    optimizer.step(loss)
    return dict(spec, center=center.tolist(), weight=weights.detach().tolist(), bias=bias.detach().tolist())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="新的输出文件路径")
    args = parser.parse_args()
    model = Path(__file__).resolve().parents[2] / "商城系统/models/bge-small-zh-dialogue"
    reference = json.loads(Path(__file__).with_name("初轮意图头.json").read_bytes())
    result = fit(model, reference)
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(result, output, ensure_ascii=False, separators=(",", ":"))
        output.write("\n")
