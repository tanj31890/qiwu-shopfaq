"""Inference for the frozen merchant-only head. Scores order proposals only."""

from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
from unicodedata import normalize


MAX_TOKENS = 164
HIDDEN_SIZE = 1024
HEAD_WIDTH = 48
ARM = "merchant_only"
ARMS = {ARM, "xpqa_then_merchant"}


def _terms(text):
    compact = re.sub(r"[\W_]+", "", normalize("NFKC", text).casefold())
    return {compact[i:i + width] for width in (1, 2, 3) for i in range(len(compact) - width + 1)}


class BgeApplicabilityScores:
    """Reuse LocalScores' cross-encoder and attach the reviewed v69 weights."""

    def __init__(self, base_scorer, checkpoint: Path, expected_sha256: str):
        if not isinstance(expected_sha256, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", expected_sha256):
            raise ValueError("Expected the SHA-256 of the applicability checkpoint")
        self.torch = torch = base_scorer.torch
        self.model = model = base_scorer.model
        self.tokenizer = base_scorer.tokenizer
        self.device = torch.device(base_scorer.device)
        self.batch_size = base_scorer.batch_size
        self.lock = base_scorer.lock
        config = model.config
        if (base_scorer.embedding or getattr(config, "model_type", None) != "xlm-roberta"
                or getattr(config, "hidden_size", None) != HIDDEN_SIZE or getattr(config, "num_labels", None) != 1
                or not callable(getattr(model, "roberta", None)) or not callable(getattr(model, "classifier", None))
                or model.training):
            raise ValueError("The applicability head requires an evaluation-mode BGE XLM-R cross-encoder")
        if type(self.batch_size) is not int or self.batch_size < 1:
            raise ValueError("The cross-encoder batch size must be a positive integer")

        payload = Path(checkpoint).read_bytes()
        self.checkpoint_sha256 = sha256(payload).hexdigest()
        if self.checkpoint_sha256 != expected_sha256.lower():
            raise ValueError("Applicability checkpoint SHA-256 mismatch")
        weights = torch.load(BytesIO(payload), map_location="cpu", weights_only=True)
        if not isinstance(weights, dict) or weights.keys() != ARMS or not isinstance(weights[ARM], dict):
            raise ValueError("Invalid applicability checkpoint arms")
        state = weights[ARM]
        shapes = {"0.weight": (HEAD_WIDTH, HIDDEN_SIZE + 2), "0.bias": (HEAD_WIDTH,),
                  "3.weight": (1, HEAD_WIDTH), "3.bias": (1,)}
        if state.keys() != shapes.keys() or any(
            not isinstance(value, torch.Tensor) or value.dtype != torch.float32 or value.layout != torch.strided
            or tuple(value.shape) != shapes[key] or not torch.isfinite(value).all()
            for key, value in state.items()
        ):
            raise ValueError("Invalid merchant-only applicability weights")

        nn = torch.nn
        with torch.random.fork_rng(devices=[]):
            self.head = nn.Sequential(nn.Linear(HIDDEN_SIZE + 2, HEAD_WIDTH, dtype=torch.float32),
                                      nn.GELU(), nn.Dropout(0.1), nn.Linear(HEAD_WIDTH, 1, dtype=torch.float32))
        self.head.load_state_dict(state, strict=True)
        self.head.to(self.device).eval().requires_grad_(False)

    def __call__(self, question, passages) -> list[float]:
        if not isinstance(question, str) or isinstance(passages, (str, bytes)):
            raise ValueError("Expected a question and a sequence of passages")
        passages = list(passages)
        if not passages:
            return []
        if not all(isinstance(passage, str) for passage in passages):
            raise ValueError("Expected textual passages")
        torch = self.torch
        question_terms = _terms(question)
        scores = []
        with self.lock, torch.inference_mode():
            for start in range(0, len(passages), self.batch_size):
                batch = passages[start:start + self.batch_size]
                ids = self.tokenizer([question] * len(batch), batch, add_special_tokens=True,
                                     truncation=False, verbose=False)["input_ids"]
                if len(ids) != len(batch) or any(not 0 < len(tokens) <= MAX_TOKENS for tokens in ids):
                    raise ValueError("Question and passage exceed the trained applicability input scope")
                encoded = self.tokenizer.pad({"input_ids": ids}, return_tensors="pt").to(self.device)
                with torch.autocast(device_type="cuda", dtype=torch.bfloat16, enabled=self.device.type == "cuda"):
                    hidden = self.model.roberta(**encoded).last_hidden_state
                    logits = self.model.classifier(hidden).flatten().float()
                cls = hidden[:, 0].float()
                if cls.shape != (len(batch), HIDDEN_SIZE) or logits.shape != (len(batch),):
                    raise ValueError("Unexpected cross-encoder applicability feature shape")
                if not torch.isfinite(cls).all() or not torch.isfinite(logits).all():
                    raise ValueError("Nonfinite cross-encoder applicability features")
                lexical = []
                for passage in batch:
                    terms = _terms(passage)
                    lexical.append(len(question_terms & terms) / max(1, len(terms)))
                lexical = torch.tensor(lexical, dtype=torch.float32, device=self.device)
                features = torch.cat((cls, logits.clamp(-16, 16).unsqueeze(1) / 4.0, lexical.unsqueeze(1)), dim=1)
                logits = self.head(features).reshape(-1)
                if not torch.isfinite(logits).all():
                    raise ValueError("Nonfinite merchant-only applicability scores")
                scores.extend(logits.cpu().tolist())
        return scores
