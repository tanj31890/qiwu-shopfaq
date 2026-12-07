"""Score the released five-way intent head on training and regression texts."""
from collections import Counter
import csv
from hashlib import file_digest, sha256
import json
from pathlib import Path
import unicodedata

import torch
from transformers import AutoModel, AutoTokenizer


OUT = Path(__file__).resolve().parent
REPO = OUT.parents[1]
MODEL = REPO / '商城系统/models/bge-small-zh-dialogue'


def normalize(question):
    return ''.join(char for char in unicodedata.normalize('NFKC', question).casefold()
                   if not char.isspace() and not unicodedata.category(char).startswith('P'))


def regression_cases():
    source = REPO / '训练与实验/对话意图/实验/held-out.json'
    historical = json.loads(source.read_bytes())
    for split in ('examples', 'held_out'):
        for row in historical[split]:
            if row.get('alternate') or row.get('direction') == 'ambiguous':
                continue
            intent = row['intent']
            if intent == 'original':
                label = 'recent' if row['direction'] == 'relative' and row['index'] == 1 else 'older'
            else:
                label = {'previous_reply': 'assistant', 'recheck': 'recheck', 'product': 'business'}[intent]
            yield dict(question=row['question'], label=label, source=f'{source.name}:{split}')
    with (OUT / '意图功能用例.tsv').open(encoding='utf-8-sig', newline='') as stream:
        for row in csv.DictReader(stream, delimiter='\t'):
            check = REPO / '商城系统/checks' / row['source']
            assert row['question'] in check.read_text(encoding='utf-8'), row
            yield row


def main():
    head = (MODEL / 'intent.json').read_bytes()
    config = json.loads(head)
    labels = config['labels']
    for name, expected in config['encoder_sha256'].items():
        with (MODEL / name).open('rb') as stream:
            assert file_digest(stream, 'sha256').hexdigest() == expected, name

    train = [dict(label=label, question=question) for label in labels
             for question in config['training_rows'][label]]
    training_keys = {normalize(row['question']) for row in train}
    test = {}
    training_overlap = []
    for row in regression_cases():
        key = normalize(row['question'])
        if key in training_keys:
            training_overlap.append(row)
        else:
            existing = test.setdefault(key, row)
            assert existing['label'] == row['label'], (existing, row)

    # These frozen items ask about selected products, either an available
    # specification or one missing from the snapshot. Both are business intent.
    existing_keys = training_keys | set(test)
    product_test = []
    for filename, subset in (('端到端同题结果.json','generalization'), ('新增商品问答结果.json','new')):
        source = json.loads((OUT / filename).read_bytes())
        rows = source['rows'] if subset=='new' else source['panels'][subset]['rows']
        for row in rows:
            case = row['case']
            assert case['group'] in ('paraphrase','unsupported')
            key = normalize(case['question'])
            if key in existing_keys:
                continue
            existing_keys.add(key)
            product_test.append(dict(question=case['question'], label='business', source=filename,
                                     id=case['id'], group=case['group']))

    torch.set_num_threads(2)
    tokenizer = AutoTokenizer.from_pretrained(MODEL, local_files_only=True, trust_remote_code=False)
    encoder = AutoModel.from_pretrained(MODEL, local_files_only=True, use_safetensors=True,
                                        trust_remote_code=False).eval()
    center, weight, bias = (torch.tensor(config[key]) for key in ('center', 'weight', 'bias'))
    for filename, rows, metadata in (
        ('意图商品分差.json', product_test, {}),
        ('意图训练分差.json', train, {}),
        ('意图复测分差.json', list(test.values()), {'excluded_training_overlap': training_overlap}),
    ):
        with torch.inference_mode():
            for offset in range(0, len(rows), 16):
                batch = rows[offset:offset + 16]
                tokens = tokenizer([row['question'] for row in batch], padding=True, truncation=True,
                                   max_length=112, return_tensors='pt')
                embeddings = torch.nn.functional.normalize(encoder(**tokens).last_hidden_state[:, 0], dim=-1)
                logits = ((embeddings - center) * config['scale']) @ weight.T + bias
                for row, scores in zip(batch, logits.tolist()):
                    row['scores'] = scores
                    row['prediction'] = labels[scores.index(max(scores))]
        result = dict(head_sha256=sha256(head).hexdigest(), encoder_sha256=config['encoder_sha256'],
                      labels=labels, rows=rows, **metadata)
        (OUT / filename).write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(filename, Counter((r['label'], r['prediction']) for r in rows))


if __name__ == '__main__':
    main()
