"""Check the enlarged fit against the actual BGE tokenizer without loading tensors."""

import argparse
import ast
import json
from pathlib import Path

from plan import DATA, WORK, core


def check(base):
    from tokenizers import Tokenizer

    pin = core.read(WORK/'v151-maturity/bge.json')['files']['tokenizer.json']
    if core.hash_file(base/'tokenizer.json') != pin:
        raise ValueError('Unexpected tokenizer revision')
    functions = {'task', 'use_null', 'render', 'prepare', 'catalogue'}
    engine = WORK/'v151-maturity/engine.py'
    text = ast.parse(engine.read_bytes())
    definitions = [node for node in text.body if isinstance(node, ast.FunctionDef) and node.name in functions]
    null_constant = next(node for node in text.body if isinstance(node, ast.Assign) and any(
        isinstance(target, ast.Name) and target.id == 'NULL' for target in node.targets))
    namespace = {'json':json}
    exec(compile(ast.Module(body=[null_constant, *definitions], type_ignores=[]), str(engine), 'exec'), namespace)
    cards = namespace['catalogue'](DATA)
    train, dev = [namespace['prepare'](DATA/name, cards) for name in ('train.jsonl', 'dev.jsonl')]
    expected = core.read(DATA/'receipt.json')['rows']
    if len(train) != expected['train']['total'] or len(dev) != expected['dev']['total']:
        raise ValueError('Prepared fit does not match its release counts')
    added = train[expected['train']['from_v166']:]
    pairs = [(question, card) for question, ids, _, _ in added for card in
             [*(cards[key] for key in ids), namespace['NULL']]]
    tokenizer = Tokenizer.from_file(str(base/'tokenizer.json'))
    lengths = [len(record.ids) for record in tokenizer.encode_batch(pairs)]
    if max(lengths) > 256 or len(added) != 120 or sum(not row[2] for row in added) != 60:
        raise ValueError('New contrast groups have truncation or unexpected labels')
    return dict(tokenizer_sha256=pin, train_prepared=len(train), dev_prepared=len(dev), new_groups=len(added),
                new_pairs=len(pairs), new_null_groups=60, max_pair_tokens=max(lengths), truncated_pairs=0)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('base', type=Path)
    print(json.dumps(check(parser.parse_args().base), sort_keys=True))
