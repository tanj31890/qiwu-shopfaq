"""Offline, read-only field proposal. The caller owns entity binding and fact rendering."""

import json
import math
from pathlib import Path
import re
import unicodedata


FORMAT = "shopfaq-field-router-v1"
UNKNOWN = "__unknown__"
# The one-card endpoint can quote a registered fact. These requests require
# a different source or more than one answer, even if a known field is mentioned.
OUTSIDE_ONE_CARD = re.compile(
    r"过敏|刺激性|安全认证|检测报告|第三方检测|甲醛|无毒|保修|保险|索赔|赔付|退款|运费|"
    r"估价|估值|成本|报价|免邮|售价|转卖|"
    r"(?:和|跟|及|、).{1,28}(?:都(?:说|告诉|给|列|要)|一起(?:说|报|查)|分别)|"
    r"还有.{1,16}(?:多少|什么)|以及.{1,16}(?:多少|什么)"
)


def normalize(question, scope_words=()):
    def folded(s):
        return unicodedata.normalize("NFKC", s).casefold()

    text = folded(question)
    for name in sorted({folded(s) for s in scope_words if s}, key=lambda s: (-len(s), s)):
        text = text.replace(name, " ")
    text = re.sub(r"\d+(?:\.\d+)?", "#", text)
    return re.sub(r"[^\w\u3400-\u9fff#]+", " ", text).strip()


def features(text):
    terms = set()
    for part in text.split():
        for n in (1, 2, 3):
            terms.update(part[start:start + n] for start in range(len(part) - n + 1))
    return terms


def candidate_scope(product_id, candidates):
    """Check reference identity and provenance for both field model adapters."""
    if not isinstance(product_id, str) or not product_id or "/" in product_id:
        return None, None, "unbound_product"
    refs, variants, words = {}, set(), {product_id}
    for doc in candidates:
        if not isinstance(doc, dict):
            return None, None, "invalid_scope"
        ref, topic = doc.get("id"), doc.get("topic")
        if (not isinstance(ref, str) or not ref.startswith(product_id + "/")
                or not ref[len(product_id) + 1:] or not isinstance(topic, str) or not topic
                or doc.get("product_id", product_id) != product_id):
            return None, None, "invalid_scope"
        if ref in refs and refs[ref] != doc:
            return None, None, "conflicting_source"
        refs[ref] = doc
        variant = doc.get("variant")
        if variant is not None and not isinstance(variant, str):
            return None, None, "invalid_scope"
        variants.add(variant or None)
        words.update(str(doc[k]) for k in ("product_name", "variant") if doc.get(k))
    if len(variants) > 1 or not refs:
        return None, None, "invalid_scope"
    return refs, words, None


class SemanticEvidence:
    """Predict a field before binding it to one of the caller's candidate references."""

    @classmethod
    def load(cls, path):
        path = Path(path)
        spec = json.loads(path.read_text(encoding="utf-8"))
        if spec.get("format") in {"shopfaq-bge-shadow-v1", "shopfaq-bge-catalogue-v1"}:
            from bge_field_shadow import BgeFieldShadow
            return BgeFieldShadow.from_spec(spec, path.parent)
        return cls(spec)

    def __init__(self, model):
        if model.get("format") != FORMAT:
            raise ValueError("Unsupported field model")
        self.labels = model["labels"]
        self.intercept = model["intercept"]
        self.terms = model["terms"]
        self.confidence_threshold = model["thresholds"]["confidence"]
        self.margin_threshold = model["thresholds"]["margin"]
        if (len(self.labels) < 3 or UNKNOWN not in self.labels
                or len(set(self.labels)) != len(self.labels)
                or len(self.intercept) != len(self.labels)
                or not all(math.isfinite(x) for x in self.intercept)
                or not all(0 <= x <= 1 for x in (self.confidence_threshold, self.margin_threshold))
                or not self.terms):
            raise ValueError("Invalid field model parameters")
        for term, row in self.terms.items():
            if (not 1 <= len(term) <= 3 or len(row) != 1 + len(self.labels)
                    or row[0] <= 0 or not all(math.isfinite(x) for x in row)):
                raise ValueError("Invalid field model feature")

    def scores(self, question, scope_words=()):
        """Probabilities over *all* labels, including unknown and absent fields."""
        terms = features(normalize(question, scope_words))
        rows = [self.terms[t] for t in sorted(terms) if t in self.terms]
        norm = math.sqrt(sum(row[0] ** 2 for row in rows))
        if not norm:
            return []
        logits = self.intercept.copy()
        for row in rows:
            scale = row[0] / norm
            for i, weight in enumerate(row[1:]):
                logits[i] += scale * weight
        peak = max(logits)
        probs = [math.exp(x - peak) for x in logits]
        total = sum(probs)
        return sorted(((score / total, label) for score, label in zip(probs, self.labels)), reverse=True)

    def propose(self, question, product_id, candidates):
        def abstain(reason, confidence=0.0, margin=0.0):
            return dict(action="abstain", ref=None, intent=None, reason=reason,
                        confidence=confidence, margin=margin)

        if not isinstance(question, str) or not 0 < len(question) <= 1200:
            return abstain("invalid_question")
        if OUTSIDE_ONE_CARD.search(question):
            return abstain("outside_single_fact")
        refs, words, reason = candidate_scope(product_id, candidates)
        if reason:
            return abstain(reason)
        scores = self.scores(question, words)
        if not scores:
            return abstain("no_known_terms")
        (confidence, label), (runner_up, _) = scores[:2]
        margin = confidence - runner_up
        if label == UNKNOWN or confidence < self.confidence_threshold or margin < self.margin_threshold:
            return abstain("unknown_or_uncertain", confidence, margin)
        matching = [ref for ref, doc in refs.items() if doc["topic"] == label]
        if len(matching) != 1:
            return abstain("missing_or_ambiguous_field", confidence, margin)
        return dict(action="answer", intent=label, ref=matching[0], reason="field_match",
                    confidence=confidence, margin=margin)
