"""A confidence layer for the v169 field ranker's first candidate."""

import json
import math
from pathlib import Path
import re
from unicodedata import normalize


def letters(text):
    return re.sub(r"[^0-9a-z\u3400-\u9fff]", "", normalize("NFKC", text).casefold())


def overlaps(question, name, role):
    specification = letters(name + " " + role[1])
    return [
        sum(question[i:i+size] in specification for i in range(len(question)-size+1))
        / max(1, len(question)-size+1)
        for size in (2, 4)
    ]


def features(question, ranking, roles):
    (top_score, top), (second_score, second) = ranking[:2]
    text = letters(question)
    first = overlaps(text, top, roles[top])
    next_best = overlaps(text, second, roles[second])
    return [top_score, top_score-second_score, *first,
            *(left-right for left,right in zip(first,next_best,strict=True))]


def confidence(parameters, vector):
    model = parameters["weights"]
    return model[0] + math.fsum(
        weight * (value-mean) / scale
        for value,mean,scale,weight in zip(vector,parameters["mu"],parameters["sd"],model[1:],strict=True)
    )


def load(checkpoint_sha256):
    data = json.loads(Path(__file__).with_suffix(".json").read_bytes())
    if data["checkpoint_sha256"] != checkpoint_sha256 or data["version"] != 1:
        return None
    return data