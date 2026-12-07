"""Character n-gram classifier for a read-only service routing proposal."""

from collections import Counter
from functools import lru_cache
import json
import math
from pathlib import Path
import re
import unicodedata


LABELS = ('eligibility', 'claim', 'settlement', 'parcel', 'other')
MODEL = Path(__file__).with_name('service-intent-model.json')
FORMAT = 'shopfaq-service-char-linear-v1'
SEGMENTS = re.compile(r'[a-z]+|[0-9]+|[\u3400-\u9fff]+')


def grams(text):
    features = Counter()
    for token in SEGMENTS.findall(unicodedata.normalize('NFKC', text).lower()):
        if token.isascii():
            features['#' if token.isdigit() else token[:24]] += 1
            continue
        for size in (1, 2, 3):
            features.update(token[i:i + size] for i in range(len(token) - size + 1))
    return features


def vector(text, vocabulary):
    weighted = [(part, (1 + math.log(count)) * vocabulary[part][0])
                for part, count in sorted(grams(text).items()) if part in vocabulary]
    norm = math.sqrt(sum(x * x for _, x in weighted))
    return [(part, x / norm) for part, x in weighted] if norm else []


def logits(text, data):
    scores = data['bias'][:]
    for part, value in vector(text, data['weights']):
        row = data['weights'][part]
        for i in range(len(scores)):
            scores[i] += value * row[i + 1]
    return scores


def rank(text, data):
    scores = logits(text, data)
    first, second = sorted(range(len(scores)), key=scores.__getitem__, reverse=True)[:2]
    return LABELS[first], scores[first] - scores[second]


@lru_cache(maxsize=1)
def load_model():
    data = json.loads(MODEL.read_bytes())
    if data['format'] != FORMAT or tuple(data['labels']) != LABELS:
        raise ValueError('Unexpected service classifier format')
    return data


def propose(text):
    """Return a candidate topic. Binding and evidence checks belong to the caller."""
    if not isinstance(text, str) or not 1 <= len(text) <= 512:
        return None
    data = load_model()
    topic, gap = rank(text, data)
    limit = data['minimum_margin'].get(topic)
    return topic if limit is not None and gap >= limit else None
