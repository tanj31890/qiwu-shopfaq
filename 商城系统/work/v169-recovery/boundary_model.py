"""Portable inference for a calibrated model of measurement meaning."""

from functools import lru_cache
import json
import math
from pathlib import Path
import re
import unicodedata

from boundary_intent import BOUNDARY_CLASSES, intent, kind

HERE=Path(__file__).resolve().parent


def terms(text):
    clean=re.sub(r"[^\w\u3400-\u9fff]","",unicodedata.normalize("NFKC",text).casefold())
    return [clean[i:i+n] for n in (1,2,3) for i in range(len(clean)-n+1)]


@lru_cache(maxsize=1)
def parameters():
    path=HERE/"boundary-model.json"
    if not path.is_file():
        return None
    model=json.loads(path.read_bytes())
    if model["format"]!=1:
        raise ValueError("Unsupported semantic classifier format")
    return model


def predict(text):
    model=parameters()
    if not model:
        return None,0.
    ids=sorted({model["vocab"][term] for term in terms(text) if term in model["vocab"]})
    if len(ids)<4:
        return None,0.
    divisor=math.sqrt(len(ids))
    hidden=[math.tanh(b+sum(model["hidden"][i][j] for i in ids)/divisor) for j,b in enumerate(model["bias"])]
    scores=[b+math.fsum(x*w for x,w in zip(hidden,weights,strict=True))
            for b,weights in zip(model["out_bias"],model["output"],strict=True)]
    peak=max(scores)
    confidence=1/math.fsum(math.exp(value-peak) for value in scores)
    return BOUNDARY_CLASSES[scores.index(peak)],confidence


def promote(turns, order, descriptions=None):
    """Only reorder when an applicable field uniquely expresses a measured boundary."""
    model=parameters()
    if not model:
        return tuple(order),False
    selected=intent(turns)
    definitions=descriptions or {}
    types={field:kind(field,definitions.get(field,"")) for field in order}
    if selected is None or len(set(types.values())-{"other"})<2:
        return tuple(order),False
    label,p= predict(selected[0])
    matches=[field for field in order if types[field]==label]
    if label in (None,"other") or p<model["threshold"] or len(matches)!=1:
        return tuple(order),False
    first=matches[0]
    return (first,*(field for field in order if field!=first)),selected[1]
