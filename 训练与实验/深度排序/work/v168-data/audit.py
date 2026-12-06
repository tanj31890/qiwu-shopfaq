from collections import Counter
import json
from pathlib import Path
import re

WORK = Path(__file__).resolve().parents[1]
PATHS = {
    'train': WORK / 'v167-data/dataset/train.jsonl',
    'dev': WORK / 'v167-data/dataset/dev.jsonl',
    'public_primary': WORK / 'v163-data/cases.jsonl',
    'public_companion': WORK / 'v165-training/companion/cases.jsonl',
}
STRONG_CORRECTION = re.compile(r'说错了|写错了|刚才.{0,12}(错|说反|看反|搞混)|改用|改成|换成|更正|不用.{1,12}用|不是.{1,15}是')

def summarize(path):
    rows = [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]
    dialogs = Counter(tuple(row['turns']) for row in rows)
    marker = [turns for turns in dialogs if len(turns)>1 and any(STRONG_CORRECTION.search(x) for x in turns[1:])]
    return {
        'rows':len(rows), 'unique_dialogues':len(dialogs), 'unique_first_turns':len({t[0] for t in dialogs}),
        'unique_final_turns':len({t[-1] for t in dialogs}),
        'rows_by_turn_count':dict(sorted(Counter(len(row['turns']) for row in rows).items())),
        'unique_by_turn_count':dict(sorted(Counter(map(len, dialogs)).items())),
        'max_exact_dialogue_weight':max(dialogs.values()),
        'dialogs_with_later_explicit_correction_marker':len(marker),
        'rows_with_later_explicit_correction_marker':sum(dialogs[t] for t in marker),
        'page_revision_template_dialogues':sum(any(re.fullmatch(r'我看错资料页码了，改用.+前面的问题照旧。', x) for x in t[1:]) for t in marker),
        'marker_examples':marker[:5],
        'scenario_counts':Counter(row.get('scenario','unavailable') for row in rows),
    }

if __name__ == '__main__':
    print(json.dumps({key:summarize(path) for key,path in PATHS.items()}, ensure_ascii=False, indent=2))


