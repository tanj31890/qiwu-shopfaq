"""Experimental package parser from frozen local BGE embeddings and encoder layers."""
from functools import lru_cache
import os
from pathlib import Path
from unicodedata import normalize

from quantity_language import ITEM_UNITS, NUMBER, clean_noun, syntax_frame


LABELS = (None, "count", "included")
QUANTITY_LABELS = (None, "count", "included", "capacity", "required", "purchase")
UNITS = frozenset("套盒包箱袋罐筒匣联筐瓶桶")
MINIMUM = .84
LAYERS = 6
DIM = 256
MAX_LENGTH = 128
CHECKPOINT = Path(__file__).with_name("package_understanding.pt")
QUANTITY_CHECKPOINT = Path(__file__).with_name("quantity_intent.pt")


class LocalEncoder:
    def __init__(self, base, layers=LAYERS):
        import torch
        from safetensors import safe_open
        from tokenizers import Tokenizer

        self.torch = torch
        self.tokenizer = Tokenizer.from_file(str(base / "tokenizer.json"))
        self.tokenizer.enable_truncation(MAX_LENGTH)
        # safetensors exposes PyTorch tensors backed by its mmap. Lookup touches
        # only the small subset of vocabulary rows relevant to the batch.
        with safe_open(base / "model.safetensors", framework="pt") as model:
            wanted = ("roberta.embeddings.", *(f"roberta.encoder.layer.{i}." for i in range(layers)))
            self.state = {name.removeprefix("roberta."): model.get_tensor(name)
                          for name in model.keys() if name.startswith(wanted)}
        self.layers = layers
        generator = torch.Generator().manual_seed(64013)
        self.projection = torch.randn((1024, DIM), generator=generator) / DIM**.5

    def encode(self, texts):
        torch = self.torch
        from torch.nn import functional as F

        records = self.tokenizer.encode_batch(texts)
        width = max(len(record.ids) for record in records)
        ids = torch.full((len(records), width), 1, dtype=torch.long)
        for row, record in enumerate(records):
            ids[row, :len(record.ids)] = torch.tensor(record.ids)
        valid = ids.ne(1)
        positions = valid.cumsum(dim=1).mul(valid).add(1)
        w = self.state

        def norm(values, key):
            return F.layer_norm(values, (1024,), w[key + ".weight"], w[key + ".bias"], 1e-5)

        def linear(values, key):
            return F.linear(values, w[key + ".weight"], w[key + ".bias"])

        def projections(values, prefix):
            return [linear(values, prefix + name).view(len(records), width, 16, 64).transpose(1, 2)
                    for name in ("query", "key", "value")]

        with torch.no_grad():
            state = F.embedding(ids, w["embeddings.word_embeddings.weight"])
            state += F.embedding(positions, w["embeddings.position_embeddings.weight"])
            state += w["embeddings.token_type_embeddings.weight"][0]
            state = norm(state, "embeddings.LayerNorm")
            for layer in range(self.layers):
                p = f"encoder.layer.{layer}."
                q, k, v = projections(state, p + "attention.self.")
                attended = F.scaled_dot_product_attention(q, k, v, attn_mask=valid[:, None, None, :])
                attended = attended.transpose(1, 2).reshape(len(records), width, 1024)
                state = norm(state + linear(attended, p + "attention.output.dense"), p + "attention.output.LayerNorm")
                activated = F.gelu(linear(state, p + "intermediate.dense"))
                state = norm(state + linear(activated, p + "output.dense"), p + "output.LayerNorm")
            features = state @ self.projection
        return features, [record.offsets for record in records]


def make_head(torch, intent_count=len(LABELS)):
    nn = torch.nn

    class Head(nn.Module):
        def __init__(self):
            super().__init__()
            self.project = nn.Sequential(nn.LayerNorm(DIM), nn.Linear(DIM, 80), nn.GELU(), nn.Dropout(.12))
            self.context = nn.GRU(80, 48, batch_first=True, bidirectional=True)
            self.intent = nn.Linear(192, intent_count)
            self.span = nn.Linear(96, 3)
            self.boundary = nn.Linear(96, 4)

        def forward(self, xs, lengths):
            embed = self.project(xs)
            packed = nn.utils.rnn.pack_padded_sequence(embed, lengths.cpu(), batch_first=True, enforce_sorted=False)
            encoded, _ = self.context(packed)
            state, _ = nn.utils.rnn.pad_packed_sequence(encoded, batch_first=True, total_length=xs.shape[1])
            positions = torch.arange(xs.shape[1], device=xs.device)[None, :]
            mask = (positions < lengths[:, None]).unsqueeze(-1)
            mx = state.masked_fill(~mask, -100).amax(dim=1)
            mean = (state * mask).sum(dim=1) / lengths[:, None]
            boundaries = self.boundary(state).masked_fill(~mask, -100)
            return self.intent(torch.cat((mx, mean), dim=-1)), self.span(state), boundaries

    return Head()


def decode(text, offsets, tokens, boundaries, units=UNITS):
    """Choose the highest-scoring contiguous span, allowing an absent unit."""
    def choose(tag):
        left_axis = 2 * (tag - 1)
        right_axis = left_axis + 1
        absent = boundaries[0][left_axis] + boundaries[0][right_axis]
        best_score, best_span = absent, None
        for left, (start, stop) in enumerate(offsets):
            if start == stop:
                continue
            evidence = 0.
            for right in range(left, min(left + 9, len(offsets))):
                right_start, end = offsets[right]
                if right_start == end or end - start > 20:
                    break
                evidence += tokens[right][tag] - tokens[right][0]
                value = text[start:end].strip(" \t?!.，,。；;")
                if not value or (tag == 2 and value not in units):
                    continue
                score = boundaries[left][left_axis] + boundaries[right][right_axis] + .22 * evidence / (right - left + 1)
                if score > best_score:
                    best_score, best_span = score, value
        return best_span

    return choose(1), choose(2)


@lru_cache(maxsize=1)
def load(base, checkpoint):
    try:
        import torch
        state = torch.load(checkpoint, map_location="cpu", weights_only=True)
        if state["version"] != 1:
            return None
        encoder = LocalEncoder(base, layers=state["layers"])
        head = make_head(torch)
        head.load_state_dict(state["weights"])
        return torch, encoder, head.eval()
    except (ImportError, OSError, RuntimeError, ValueError, KeyError):
        return None


@lru_cache(maxsize=1)
def load_quantity_head():
    try:
        import torch
        state = torch.load(QUANTITY_CHECKPOINT, map_location="cpu", weights_only=True)
        if state["version"] != 1 or state["labels"] != QUANTITY_LABELS:
            return None
        head = make_head(torch, len(QUANTITY_LABELS))
        head.load_state_dict(state["weights"])
        return head.eval()
    except (ImportError, OSError, RuntimeError, ValueError, KeyError):
        return None


def uncertain_quantity(text, features, offsets, length):
    """Resolve additional read-only frames when the explicit scopes did not match."""
    if not NUMBER.search(text):
        return None
    head = load_quantity_head()
    if head is None:
        return None
    logits, spans, boundaries = head(features, length)
    probability, intent = logits.softmax(-1)[0].max(0)
    kind = QUANTITY_LABELS[int(intent)]
    if kind not in {"capacity", "required", "purchase"} or float(probability) < .87:
        return None
    units = UNITS | set(ITEM_UNITS) if kind == "purchase" else UNITS
    obj, unit = decode(text, offsets, spans[0].tolist(), boundaries[0].tolist(), units)
    return {"kind": kind, "object": clean_noun(obj or ""), "unit": unit, "via": "bge"}


def parse_package_question(question):
    """Return the same read-only intent and span schema as the current parser."""
    if not isinstance(question, str) or not 1 <= len(question.strip()) <= MAX_LENGTH:
        return None
    text = normalize("NFKC", question.strip())
    grounded, unrelated = syntax_frame(text)
    if unrelated:
        return None
    if grounded and grounded["kind"] in {"purchase", "capacity", "required", "volume", "compatibility"}:
        return {**grounded, "via": "syntax"}

    import field_suggestions

    base = os.getenv(field_suggestions.BASE_ENV)
    loaded = load(Path(base), CHECKPOINT) if base else None
    if not loaded:
        return {**grounded, "via": "syntax"} if grounded else None
    torch, encoder, head = loaded
    with torch.inference_mode():
        features, offsets = encoder.encode([text])
        features = features.half().float()
        length = torch.tensor([len(offsets[0])])
        logits, spans, boundaries = head(features, length)
        confidence, intent = logits.softmax(-1)[0].max(0)
        kind = LABELS[int(intent)]
        if kind is None or float(confidence) < MINIMUM:
            return {**grounded, "via": "syntax"} if grounded else uncertain_quantity(text, features, offsets[0], length)
        obj, unit = decode(text, offsets[0], spans[0].tolist(), boundaries[0].tolist())
    if grounded:
        if grounded["kind"] != kind:
            return {**grounded, "via": "syntax"}
        # Syntax marks a local noun slot. Prefer its full extent when the BGE
        # pointer selects a contained fragment or points at the subject instead.
        return {**grounded, "via": "hybrid"}
    noun = clean_noun(obj or "")
    return {"kind": kind, "object": noun, "unit": unit, "via": "bge"} if noun else None
