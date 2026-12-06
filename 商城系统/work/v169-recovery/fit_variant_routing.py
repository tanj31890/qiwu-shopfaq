from pathlib import Path
import json
from fit_service_intent_model import fit
from service_intent_model import logits
from variant_features import routing_text
from receipt_observation import variant_eligible

ROOT = Path(__file__).parent
LABELS = ("delivery","selection","other")
def main():
    corpus = json.loads((ROOT/"variant-routing-data.json").read_bytes())
    rows = sorted({(sentence.replace("A",a).replace("B",b),label)
                   for label,templates in corpus["train"].items() for sentence in templates for a,b in corpus["pairs"]})
    model = fit(sorted({(routing_text(text),label) for text,label in rows}), LABELS)
    def scores(text):
        values=sorted(zip(logits(routing_text(text),model),LABELS),reverse=True)
        return values[0][1],values[0][0]-values[1][0]
    dev=[]
    for label, questions in corpus["development"].items():
        for text in questions:
            frame=variant_eligible(text)
            guess,gap=scores(text)
            if frame and guess in LABELS[:2] and frame[LABELS.index(guess)]:
                dev.append((label,guess,gap))
    model["minimum_margin"] = {label:max([1.25]+[gap+0.05 for gold,guess,gap in dev if guess==label and gold!=label]) for label in LABELS[:2]}
    (ROOT/"variant-routing-model.json").write_text(json.dumps(model,ensure_ascii=False,separators=(",",":")),encoding="utf8")
    for gold,questions in corpus["holdout"].items():
        for text in questions:
            guess,gap=scores(text)
            print(gold,guess if gap>=model["minimum_margin"].get(guess,100) else "abstain",round(gap,2),text)
if __name__=="__main__":
    main()
