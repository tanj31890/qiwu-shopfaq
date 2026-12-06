"""Continue the v169 text encoder on simulated buyer issue descriptions."""

from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
import random
import sys

from claim_language import LABELS, WEIGHTS, advise, evidence, predict, rule
from fit_route import features

HERE = Path(__file__).resolve().parent
SEED = 72164
TRAIN = (
    ('收到的{p}只装了主体，安装件也该配的', '包裹拆了，{p}里该有的四个头只见仨', '{p}开箱就少了说明书和底托',
     '寄来的{p}漏放了一袋散件，别的都在', '签收后发现{p}配套的头没有附', '{p}拿到时袋里就差一个防护罩',
     '到手的{p}少发一件', '盒里没给{p}的配套刷子', '我买了六份{p}，拆箱只有五份', '{p}开箱里少一盒'),
    ('到货的{p}卡扣在箱内裂了一半', '{p}刚拿到通电也不亮', '送来的{p}磕到边上变形',
     '开箱发现{p}零部件断了', '收到的{p}一拆就闻到霉味', '箱里{p}瓶盖裂开全漏液',
     '{p}刚拆包就发现四周的边都是碎的', '寄来的{p}侧边压瘪了', '{p}拿到后发现背面的涂层掉漆', '签收才发现{p}进水坏了'),
    ('我订的是长柄{p}，拿到却是短柄的', '收到的{p}和我订单上的颜色对不上', '实物是另外一个型号的{p}',
     '箱里放的{p}不是我订的型号', '下单是二代，给我的{p}是一代', '到手{p}编码和订单号码不一致',
     '收到的{p}鞋盒贴对了内部却不是买的那双', '拍的是纯色，你寄来的是印花{p}', '送来的{p}发错码了', '我选的{p}是小号，实物和单上不一样'),
    ('我不打算留{p}了，怎么把它寄回去', '收到了{p}但是尺寸不合身，能退货吗',
     '可以把这件{p}退掉么东西和页面一致', '想退掉刚买的{p}现在用不上了', '到手后不想留{p}想问怎么退',
     '我买多了，怎么把多的一件{p}寄还', '申请退{p}，不需要换', '这单{p}我不准备留下，能把钱退回来吗',
     '决定退货这件{p}，从哪个入口提交', '{p}颜色我不喜欢，想原样退货'),
    ('如果寄来的{p}发错能不能退货', '{p}还没收到为什么要显示签收', '只查一下{p}退款申请处理到哪里',
     '准备下单，{p}少一个夹子能否配上', '多久能寄到{p}呢', '未签收的{p}我要改送货地址',
     '收到{p}一个碎了，另一个还少卡扣', '我还没下单，只想知道{p}有几个配件', '撤销我的{p}退货申请',
     '只是问一下{p}退款到哪一步了', '没到手的{p}可以查运输站么', '{p}镜面看着不一样，帮我说明下有哪些颜色'),
)
DEV = (
    ('买的{p}本来有一对，拿到包里只装了一个', '签收并拆开{p}，第二个握把少了', '到货发现{p}包装没附绑带'),
    ('实物{p}侧面裂了一道口子', '刚拆箱，看到这件{p}接口坏了', '拿到这盒{p}时瓶身漏油'),
    ('到手{p}印的是L，单上选的M，实物和选择的不一致', '盒里这件{p}不是我订的系列', '订单和送来的{p}不一样'),
    ('这次想把{p}寄回商家，给我流程', '原样留着也没用，请把{p}退掉', '订错我自己选的款了，{p}不想留'),
    ('假如{p}到手发现碎了，该怎么办', '还没收到{p}要给快递电话', '这件{p}申请处理到什么进展',
     '开箱的{p}又碎又少一块', '能撤销{p}的申请吗'),
)


def fit():
    import torch
    from torch import nn
    from train_anchor import catalogue

    families = sorted({name for name, _ in catalogue()})
    random.Random(SEED).shuffle(families)
    def rows(groups, phrases):
        return [(template.format(p=product), label) for label, group in zip(LABELS, phrases, strict=True)
                for template in group for product in groups]

    train, dev = rows(families[18:], TRAIN), rows(families[:18], DEV)
    parent_path = HERE/'compat-intent-calibrated-weights.json'
    parent = json.loads(parent_path.read_bytes())
    vocab = dict(parent['vocab'])
    counts = Counter(token for text, _ in train for token in features(text))
    for token in sorted(counts):
        if counts[token] >= 5 and token not in vocab:
            vocab[token] = len(vocab)

    def arrays(samples):
        x = torch.zeros((len(samples), len(vocab)))
        for i, (text, _) in enumerate(samples):
            indices = sorted({vocab[t] for t in features(text) if t in vocab})
            x[i, indices] = 1 / max(1, math.sqrt(len(indices)))
        return x, torch.tensor([LABELS.index(label) for _, label in samples])

    torch.set_num_threads(2)
    torch.manual_seed(SEED)
    x, y = arrays(train)
    vx, vy = arrays(dev)
    net = nn.Sequential(nn.Linear(len(vocab), 32), nn.Tanh(), nn.Linear(32, len(LABELS)))
    with torch.no_grad():
        net[0].weight[:, :len(parent['vocab'])].copy_(torch.tensor(parent['hidden']).T)
        net[0].bias.copy_(torch.tensor(parent['bias']))
    optim = torch.optim.AdamW(net.parameters(), lr=.002, weight_decay=.05)
    gen = torch.Generator().manual_seed(SEED)
    best, step = None, 0
    for _ in range(16):
        for idx in torch.randperm(len(x), generator=gen).split(128):
            loss = nn.functional.cross_entropy(net(x[idx]), y[idx], label_smoothing=.05)
            optim.zero_grad(set_to_none=True)
            loss.backward()
            optim.step()
            step += 1
        with torch.no_grad():
            loss = nn.functional.cross_entropy(net(vx), vy).item()
        if best is None or loss < best[0]:
            best = (loss, step, {key: val.detach().clone() for key, val in net.state_dict().items()})
    net.load_state_dict(best[2])

    def values(tensor):
        return [round(float(v), 7) for v in tensor]

    model = dict(vocab=vocab, hidden=[values(row) for row in net[0].weight.T], bias=values(net[0].bias),
                 output=[values(row) for row in net[2].weight], out_bias=values(net[2].bias))
    development = [(actual, *predict(text, model)) for text, actual in dev
                   if len(evidence(text)) == 1 and not rule(text)]
    gains = []
    for threshold in (.40, .50, .60, .70, .80, .90, .95):
        admitted = [(a, p) for a, p, score in development if score >= threshold]
        if all(a == p for a, p in admitted):
            gains.append((len(admitted), threshold))
    model['threshold'] = max(gains, default=(0, 1.01))[1]
    model['training'] = dict(seed=SEED, train_rows=len(train), dev_rows=len(dev), train_patterns=sum(map(len, TRAIN)),
                             dev_patterns=sum(map(len, DEV)), train_families=len(families)-18, dev_families=18,
                             steps=step, selected_step=best[1], warm_start_sha256=sha256(parent_path.read_bytes()).hexdigest())
    WEIGHTS.write_text(json.dumps(model, separators=(',', ':')), encoding='utf-8')
    print(model['training'], model['threshold'], flush=True)


def assess():
    source = HERE/(sys.argv[2] if len(sys.argv) > 2 else 'claim-language-holdout.jsonl')
    cases = [json.loads(line) for line in source.read_text(encoding='utf-8-sig').splitlines() if line.strip()]
    assert len(cases) >= 40 and len({row['text'] for row in cases}) == len(cases)
    assert set(Counter(row['label'] for row in cases)) == set(LABELS)
    model = json.loads(WEIGHTS.read_bytes())
    results = [dict(row, rule=rule(row['text']), hint=advise(row['text'], model)) for row in cases]
    def score(key):
        return dict(right=sum(row[key] == row['label'] for row in results),
                    wrong=sum(bool(row[key]) and row[key] != row['label'] for row in results),
                    abstain=sum(not row[key] for row in results))
    rules, trained = score('rule'), score('hint')
    report = dict(adopted=trained['wrong'] == 0 and trained['right'] >= rules['right'] + 2,
                  training=model['training'], threshold=model['threshold'], count=len(cases), rules=rules, trained=trained,
                  model_sha256=sha256(WEIGHTS.read_bytes()).hexdigest(), panel_sha256=sha256(source.read_bytes()).hexdigest(), cases=results)
    output = HERE/(sys.argv[3] if len(sys.argv) > 3 else 'claim-language-report.json')
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print({k: v for k, v in report.items() if k != 'cases'})


if __name__ == '__main__':
    {'fit': fit, 'assess': assess}[sys.argv[1]]()
