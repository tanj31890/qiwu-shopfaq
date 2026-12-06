"""Summarize paired ordinary HTTP results and explicit state-provider fault controls."""
from collections import Counter
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
WORK=HERE.parent


def rows(path):
    return [json.loads(l) for l in path.read_bytes().splitlines()]


def main(out):
    result={}
    for suite in ("independent","historical"):
        ref=WORK/"v141-model-http"/(suite+"-off")/"responses.jsonl"
        before={(r["route"],r["key"]):r for r in rows(ref)}
        after=rows(HERE/("release-"+suite)/"responses.jsonl")
        assert len(before)==len(after)
        changes=[]
        for r in after:
            old=before[r["route"],r["key"]]
            assert old["turns_sha256"]==r["turns_sha256"]
            if old["parts"]!=r["parts"] or old["evidence"]!=r["evidence"] or old["choices"]!=r["choices"]:
                changes.append(dict(route=r["route"],id=r["key"],before=old["parts"],after=r["parts"]))
        result[suite]=dict(metrics=json.loads((HERE/("release-"+suite)/"summary.json").read_bytes()),changes=changes)
    fresh=json.loads((HERE/"release-fresh/summary.json").read_bytes())
    old=json.loads((WORK/"v141-data/new-independent/v140-baseline/score.json").read_bytes())
    result["fresh"]=dict(measured=fresh,baseline=old)
    c=json.loads((HERE/"release-controls/control-summary.json").read_bytes())
    negative=[r for r in c["rows"] if r["mode"]=="verified" and r["fault"]!="correct"]
    result["controls"]=dict(**c["counts"],injected_negative_requests=len(negative),
                            negative_new_answers=sum(r["applied"] for r in negative),private_forwarded=c["private_transmitted"])
    result["provider_results"]="Frozen catalogue proposal reference; external learned provider receipts are separately named."
    out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf8")


if __name__=="__main__":main(Path(sys.argv[1]))
