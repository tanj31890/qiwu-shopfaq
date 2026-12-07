"""在本地发布模型上计算图 6 中的两组意图分差。"""
import hashlib
import json
from pathlib import Path

import torch
from transformers import AutoModel, AutoTokenizer

out = Path(__file__).resolve().parent
repo = out.parents[1]
model_dir = repo / "商城系统/models/bge-small-zh-dialogue"
head = model_dir / "intent.json"
cfg = json.loads(head.read_bytes())
tokenizer = AutoTokenizer.from_pretrained(model_dir, local_files_only=True)
encoder = AutoModel.from_pretrained(model_dir, local_files_only=True, use_safetensors=True).eval()
rows = [(label, q) for label in cfg["labels"] for q in cfg["training_rows"][label]]
assert len(set(rows)) == len(rows)
encoded = []
w, bias, center = (torch.tensor(cfg[k]) for k in ("weight", "bias", "center"))
labels = cfg["labels"]
with torch.inference_mode():
    for start in range(0, len(rows), 24):
        batch = rows[start:start+24]
        inputs = tokenizer([q for _, q in batch], padding=True, truncation=True, max_length=112, return_tensors="pt")
        cls = torch.nn.functional.normalize(encoder(**inputs).last_hidden_state[:, 0], dim=-1)
        logits = ((cls - center) * cfg["scale"]) @ w.T + bias
        for (label, question), scores in zip(batch, logits):
            encoded.append({"label": label, "scores": scores.tolist()})
result = {"head_sha256": hashlib.sha256(head.read_bytes()).hexdigest(), "labels": labels, "rows": encoded}
(out / "意图训练分差.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf8")
