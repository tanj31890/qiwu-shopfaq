"""Local row-level applicability scoring for public catalogue shadow evaluation."""

from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import json
from math import isfinite
from pathlib import Path
import re
from threading import Lock
from unicodedata import normalize

from catalogue_reading import CatalogueConstraints, catalogue_reading, relation_conflicts
from catalogue_record import hide_source_locations, source_locations
from purchase_intent import has_instance_change
from spec_intent import has_special_scope


FORMAT = "shopfaq-catalogue-scope-v1"
BASE_REVISION = "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e"
MAX_TOKENS = 192
HIDDEN_SIZE = 1024
CONFLICT_AXES = ("subject", "condition", "basis", "source", "quantity", "variant", "instance", "unknown")
PUBLICATION = {"product_page": "原厂产品页", "specification": "原厂规格表", "manual": "原厂手册",
               "catalogue": "原厂目录", "label": "标签", "test_report": "试验报告", "registry": "公开认证"}
REGIONS = {"us": "美国", "uk": "英国", "cn": "中国", "eu": "欧洲", "fi": "芬兰", "jo": "约旦",
           "global": "全球", "apac": "亚太"}
URL = re.compile(r"https?://[^\s，。；、！？]+", re.I)


def _normalized(text):
    return normalize("NFKC", text).casefold().strip()


def _terms(text):
    letters = "".join(char for char in _normalized(text) if char.isalnum())
    return {letters[i:i + size] for size in (1, 2) for i in range(len(letters) - size + 1)}


def _redact(text, literals):
    text = URL.sub(" ", _normalized(text))
    ordered = sorted({_normalized(word) for word in literals if isinstance(word, str) and word.strip()},
                     key=lambda word: (-len(word), word))
    if ordered:
        # Do not remove a short answer literal embedded in a condition, e.g.
        # the reported value 5 must not turn a 50% load into 0%.
        expressions = [rf"(?<![a-z0-9]){re.escape(word)}(?![a-z0-9])" if word[0].isascii() and word[-1].isascii()
                       else re.escape(word) for word in ordered]
        text = re.sub("|".join(expressions), " ", text)
    return re.sub(r"\s+", " ", text).strip(" ,，.。；;:")


def _identifiers(row):
    return (row["id"], row["product_id"], row["product_name"], row.get("model_number"),
            row.get("article_or_style"), *row["aliases"])


def candidate_description(row, record):
    source = PUBLICATION.get(record.publication, "发布资料")
    if record.region in REGIONS:
        source = REGIONS[record.region] + " " + source
    if record.year:
        source += " " + record.year + "年"
    # Include the documented scope and reporting basis. The reported value,
    # SKU, individual record locator and URL stay outside model passages.
    details = [row.get("source_column_title") or row.get("source_section"), row.get("qualifier")]
    facts = (source, row["label"], *row.get("field_aliases", [])[:2], *details, row["unit"])
    literals = (*_identifiers(row), row["value"])
    return "。".join(clean for part in facts if isinstance(part, str) and (clean := _redact(part, literals)))


@dataclass(frozen=True)
class ApplicabilityInput:
    question: str
    passage: str
    signals: tuple[float, ...]


SIGNALS = ("overlap", "record_passes", "measure_passes", "constraints_pass", "explicit_conditions", "actual_input",
           "reading_matches", "reading_conflicts", "narrow_subject", "requested_source", "authoritative_source")


def applicability_inputs(question, rows, records, applicability, constraints=None, *, instance_context=""):
    constraints = constraints if constraints is not None else CatalogueConstraints.from_request(question)
    wording = hide_source_locations(question, source_locations(question))
    reading = catalogue_reading(wording)
    narrow = has_special_scope(wording)
    if not rows:
        return []
    combined = f"{instance_context}。{question}" if instance_context and instance_context not in question else question
    surface = _redact(combined, (word for row in rows for word in _identifiers(row)))
    query_terms = _terms(surface)
    result = []
    for row in rows:
        record = records[row["id"]]
        text = candidate_description(row, record)
        terms = _terms(text)
        signals = (len(query_terms & terms) / max(1, len(terms)), constraints.sources.permits(record, row),
                   constraints.measurement.permits(row), constraints.permits(row, applicability.get(row["id"]), record),
                   bool(constraints.conditions or constraints.serving_bases),
                   constraints.actual or bool(instance_context) or has_instance_change(question),
                   reading is not None and reading.field == row["field"],
                   relation_conflicts(wording, row["field"]) or reading is not None and reading.field is None,
                   narrow, bool(constraints.sources), record.issuer in {"manufacturer", "certification"})
        result.append(ApplicabilityInput(surface, text, tuple(map(float, signals))))
    return result


def scope_head(torch):
    return torch.nn.Sequential(torch.nn.Linear(HIDDEN_SIZE + 1 + len(SIGNALS), 48), torch.nn.GELU(),
                               torch.nn.Dropout(.1), torch.nn.Linear(48, 1 + len(CONFLICT_AXES)))


class FrozenScopeEncoder:
    def __init__(self, path, device="cpu"):
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        self.torch = torch
        self.device = torch.device(device)
        self.lock = Lock()
        bf16 = device == "cpu" and getattr(torch.cpu, "_is_avx512_bf16_supported", lambda: False)()
        self.tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True, trust_remote_code=False)
        self.model = AutoModelForSequenceClassification.from_pretrained(
            path, dtype=torch.bfloat16 if bf16 else torch.float32,
            local_files_only=True, trust_remote_code=False).to(self.device).eval().requires_grad_(False)
        if self.model.config.hidden_size != HIDDEN_SIZE or self.model.config.num_labels != 1:
            raise ValueError("Unexpected BGE feature width")

    def encode(self, pairs, batch_size=12):
        torch = self.torch
        if not pairs:
            return (), None, None
        tokens = self.tokenizer([pair.question for pair in pairs], [pair.passage for pair in pairs],
                                add_special_tokens=True, truncation=False, verbose=False)["input_ids"]
        # Never truncate away an asserted condition or parts of a source.
        order = sorted((i for i, token in enumerate(tokens) if 0 < len(token) <= MAX_TOKENS
                        and pairs[i].question and pairs[i].passage), key=lambda i: len(tokens[i]))
        if not order:
            return (), None, None
        features, raw_scores = [], []
        with self.lock, torch.inference_mode():
            for start in range(0, len(order), batch_size):
                indices = order[start:start + batch_size]
                inputs = self.tokenizer.pad({"input_ids": [tokens[i] for i in indices]}, return_tensors="pt").to(self.device)
                with torch.autocast(device_type="cuda", dtype=torch.bfloat16, enabled=self.device.type == "cuda"):
                    hidden = self.model.roberta(**inputs).last_hidden_state
                    logits = self.model.classifier(hidden).reshape(-1).float()
                signal = torch.tensor([pairs[i].signals for i in indices], dtype=torch.float32, device=self.device)
                features.append(torch.cat((hidden[:, 0].float(), logits.clamp(-16, 16).unsqueeze(1) / 4., signal), dim=1).cpu())
                raw_scores.append(logits.cpu())
        return order, torch.cat(features), torch.cat(raw_scores)


class CatalogueScopeModel:
    @classmethod
    def load(cls, path):
        path = Path(path)
        config = json.loads(path.read_bytes())
        if (not {"format", "model_dir", "device", "threshold"} <= config.keys() <=
                {"format", "model_dir", "device", "threshold", "checkpoint", "checkpoint_sha256"}
                or config["format"] != FORMAT or config["device"] not in {"cpu", "cuda"}):
            raise ValueError("Invalid public catalogue scope model specification")
        backbone = (path.parent / config["model_dir"]).resolve(strict=True)
        if backbone.name != BASE_REVISION:
            raise ValueError("Unexpected frozen BGE snapshot revision")
        if config["device"] == "cpu":
            import torch

            torch.set_num_threads(min(torch.get_num_threads(), 4))
        encoder = FrozenScopeEncoder(backbone, config["device"])
        head = None
        if "checkpoint" in config:
            checkpoint = (path.parent / config["checkpoint"]).read_bytes()
            if sha256(checkpoint).hexdigest() != config.get("checkpoint_sha256"):
                raise ValueError("Public scope checkpoint digest differs")
            torch = encoder.torch
            head = scope_head(torch)
            state = torch.load(BytesIO(checkpoint), weights_only=True, map_location="cpu")
            if not isinstance(state, dict) or any(not isinstance(item, torch.Tensor) or item.dtype != torch.float32
                                                  or not torch.isfinite(item).all() for item in state.values()):
                raise ValueError("Invalid scope head state")
            head.load_state_dict(state, strict=True)
            head.eval().requires_grad_(False)
        return cls(encoder, head, config["threshold"])

    def __init__(self, encoder, head, threshold):
        if type(threshold) not in (int, float) or not isfinite(threshold):
            raise ValueError("Expected a finite public scope threshold")
        self.encoder, self.head, self.threshold = encoder, head, threshold

    def predict(self, pairs):
        order, features, raw = self.encoder.encode(pairs, batch_size=8)
        records = [None] * len(pairs)
        if not order:
            return records
        with self.encoder.torch.inference_mode():
            inferred = self.head(features) if self.head is not None else None
            scores = inferred[:, 0] if inferred is not None else raw
            axes = inferred[:, 1:].argmax(dim=1).tolist() if inferred is not None else [None] * len(order)
        for index, score, axis in zip(order, scores.tolist(), axes, strict=True):
            if isfinite(score):
                accepted = score > self.threshold
                records[index] = {"score": round(score, 5), "sufficient": accepted,
                                  "conflict_axis": CONFLICT_AXES[axis] if not accepted and axis is not None else None}
        return records
