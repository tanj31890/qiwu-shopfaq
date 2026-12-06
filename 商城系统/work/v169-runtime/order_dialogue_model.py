"""Identify requests to quote an immediately preceding consultation message."""

from functools import lru_cache
from hashlib import file_digest
import json
import logging
from pathlib import Path
from threading import Lock


MODEL = Path(__file__).resolve().parents[2] / "models" / "bge-small-zh-dialogue"
_lock = Lock()


@lru_cache(maxsize=1)
def _scorer():
    try:
        config = json.loads((MODEL / "intent.json").read_bytes())
        for name, digest in config["encoder_sha256"].items():
            with (MODEL / name).open("rb") as stream:
                if file_digest(stream, "sha256").hexdigest() != digest:
                    raise ValueError(f"Dialogue encoder verification failed: {name}")
        import torch
        from transformers import AutoModel, AutoTokenizer

        tokenizer = AutoTokenizer.from_pretrained(MODEL, local_files_only=True, trust_remote_code=False)
        encoder = AutoModel.from_pretrained(MODEL, local_files_only=True, use_safetensors=True,
                                            trust_remote_code=False).eval()
        center, weight, bias = (torch.tensor(config[key]) for key in ("center", "weight", "bias"))

        @torch.inference_mode()
        def score(question):
            batch = tokenizer(question, max_length=112, truncation=True, return_tensors="pt")
            embedding = torch.nn.functional.normalize(encoder(**batch).last_hidden_state[:, 0], dim=-1)
            logits = ((embedding - center) * config["scale"]) @ weight.T + bias
            scores, indices = logits.softmax(dim=-1)[0].topk(2)
            return config["labels"][indices[0].item()], scores[0].item(), (scores[0] - scores[1]).item()

        return score
    except (ImportError, OSError, RuntimeError, ValueError) as error:
        logging.getLogger(__name__).warning("Order dialogue model unavailable: %s", error)
        return None


@lru_cache(maxsize=128)
def _prediction(question):
    with _lock:
        score = _scorer()
    return score(question) if score else ("", 0., 0.)


def asks_for_previous_question(question):
    label, confidence, margin = _prediction(question)
    return label == "recent" and confidence >= .42 and margin >= .09


def asks_for_previous_answer(question):
    label, confidence, margin = _prediction(question)
    return label == "assistant" and confidence >= .55 and margin >= .18
