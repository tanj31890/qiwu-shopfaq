"""Train a six-way quantity frame head on frozen local BGE features."""
import argparse
from collections import Counter
import json
from pathlib import Path
import random
from string import Formatter
import sys
from unicodedata import normalize

import torch
from torch.nn import functional as F


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "work" / "v169-recovery"))
from package_understanding import CHECKPOINT, LocalEncoder, QUANTITY_CHECKPOINT, QUANTITY_LABELS, decode, make_head


TRAIN = (
    ("外观有没有写颜色", "一{u}售价多少元", "插到哪种设备上有用", "{n}的材质是哪种", "外壳厚多少毫米", "怎么退这单", "里边能盛多少毫升液体", "快递什么时候送来"),
    ("打开一{u}会有几{c}{n}", "拆包装能拿出多少{c}{n}", "{n}随每{u}给几{c}", "里面数出来的{n}总共几{c}", "每{u}会配几{c}备用的{n}", "一{u}装多少{c}{n}", "里面的{n}一共多少{c}"),
    ("打开外包装会附送{n}吗", "一{u}里带不带{n}", "{n}要自己另外找还是包装里有", "商品会送一{c}{n}吗", "这个包装内有没有{n}", "{n}是随{u}一起给的吗"),
    ("上面最多摆得下几{c}{n}", "装满可以放几{c}{n}", "{n}放进去能容纳多少{c}", "一次可以挂多少{c}{n}", "这个位置能塞进几{c}{n}", "要收纳{n}能堆几{c}"),
    ("安装时要用几{c}{n}", "{n}得准备多少{c}才装得牢", "用起来需要几{c}{n}", "装配前至少备几{c}{n}", "用它工作一次得放多少{c}{n}", "{n}要用几{c}才够"),
    ("我下单买了几{u}{n}", "{n}这次总计订了几{u}", "订单上一共拍了几{u}{n}", "{n}我买了多少{u}", "这一单实际订了多少{u}{n}", "给我看下入账了几{u}{n}"),
)
DEV = (
    ("这种包装有配料表吗", "一件实际是多少钱", "外板最宽处是多少厘米", "要清洁这个部位怎么弄", "{n}加进去之后还含乳制品吗", "这件的售后进度呢"),
    ("只拆一{u}点数，{n}能数出来多少{c}", "厂家装进盒子的{n}有几{c}", "每一{u}拆了以后能看到几{c}{n}", "给的几{c}{n}全算在里面么"),
    ("这个版本会另外配上{n}还是得去买", "开{u}时{n}会跟着一起来不", "除了主品还送{n}么", "买来就有{n}还是得单配"),
    ("把位置都用上时，容得下几{c}{n}", "想往这摆{n}，堆几个还能放得下", "给{n}留的位置能容下多少{c}", "最多往里搁多少{c}{n}"),
    ("{n}没准备齐没法安装，到底要几{c}", "开始用之前需要准备多少{c}{n}才行", "要投入多少{c}{n}才能正常运转", "完整装一遍要耗掉几{c}{n}"),
    ("看购买记录的话，实际买进来多少{u}{n}", "帮我对一下当时一共订的是几{u}{n}", "这单记的是几{u}{n}", "{n}在购物记录里实际有几{u}"),
)
TRAIN_NAMES = ("方垫", "备用护片", "旋钮帽", "内芯", "装配卡扣", "弯接头", "防滑贴", "刻度棒", "固定圈", "螺纹条", "外壳塞", "分隔片")
DEV_NAMES = ("回弹簧", "短螺钉", "硅胶衬圈", "狭缝导轨", "小号滤网", "编织带", "底板柱", "缓冲球", "铜端盖")
TRAIN_CONTEXT = ("", "", "我选的是洗碟架，", "新买的设备用在值班室，", "打算先把用法弄清，", "这款给邻居家用，", "那套绿色的给我留一份，")
DEV_CONTEXT = ("", "周末加工间要用这台机器，", "这是准备放在露台上的那款，", "拎回来的物件要先核对一下，", "我们换的是小尺寸的组合，")


def generate(patterns, names, contexts, seed, repeats):
    rng = random.Random(seed)
    rows = []
    for label, templates in enumerate(patterns):
        for template in templates:
            for _ in range(repeats):
                prefix = rng.choice(contexts)
                name = rng.choice(("", "", "替换用的", "最短一档的")) + rng.choice(names)
                parts, tags = [prefix], [0] * len(prefix)
                values = {"n": (name, 1), "u": (rng.choice("盒箱袋套包瓶"), 2), "c": (rng.choice("只个件枚根颗"), 0)}
                for text, slot, _, _ in Formatter().parse(template):
                    parts.append(text)
                    tags.extend([0] * len(text))
                    if slot:
                        value, tag = values[slot]
                        parts.append(value)
                        tags.extend([tag if label else 0] * len(value))
                tail = rng.choice(("", "？", "呢？", "，我需要确认一下。"))
                rows.append((normalize("NFKC", "".join(parts) + tail), label, tags + [0] * len(tail)))
    return rows


def encode(rows, encoder):
    output = []
    rows = sorted(rows, key=lambda row: len(row[0]))
    for start in range(0, len(rows), 32):
        chunk = rows[start:start + 32]
        matrix, offsets = encoder.encode([row[0] for row in chunk])
        for features, positions, (text, label, chars) in zip(matrix, offsets, chunk):
            tags, bounds = [], []
            for left, right in positions:
                hits = Counter(chars[left:right])
                tags.append(hits.most_common(1)[0][0] if hits else 0)
            for kind in (1, 2):
                hits = [index for index, (left, right) in enumerate(positions) if kind in chars[left:right]]
                bounds.extend((hits[0], hits[-1]) if hits else (0, 0))
            output.append((features[:len(positions)].half(), text, label, positions, tags, bounds, chars))
    return output


def batches(rows, size=64):
    for start in range(0, len(rows), size):
        group = rows[start:start + size]
        length = torch.tensor([len(row[0]) for row in group])
        features = torch.nn.utils.rnn.pad_sequence([row[0].float() for row in group], batch_first=True)
        tags = torch.nn.utils.rnn.pad_sequence([torch.tensor(row[4]) for row in group], batch_first=True, padding_value=-100)
        labels = torch.tensor([row[2] for row in group])
        yield group, features, length, labels, tags, torch.tensor([row[5] for row in group])


@torch.inference_mode()
def assess(model, rows):
    actual, predicted, good, correct_object = (Counter() for _ in range(4))
    for group, features, length, _, _, _ in batches(rows):
        logits, spans, bounds = model(features, length)
        for (_, text, label, offsets, _, _, chars), confidence, tags, pointers in zip(group, logits.softmax(-1), spans, bounds):
            probability, choice = confidence.max(0)
            choice = int(choice) if float(probability) >= .87 else 0
            actual[label] += 1
            predicted[choice] += 1
            if choice == label:
                good[label] += 1
                if label:
                    obj, _ = decode(text, offsets, tags.tolist(), pointers.tolist())
                    expected = "".join(char for char, tag in zip(text, chars) if tag == 1)
                    correct_object[label] += obj == expected
    return {"actual": dict(actual), "predicted": dict(predicted), "correct": dict(good), "object": dict(correct_object)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=ROOT / "models" / "bge-reranker-v2-m3")
    parser.add_argument("--prior-supervision", type=Path,
                        help="Sample additional old training rows from a full supervision file")
    parser.add_argument("--output", type=Path, default=QUANTITY_CHECKPOINT)
    parser.add_argument("--initialize", type=Path, default=CHECKPOINT)
    parser.add_argument("--epochs", type=int, default=28)
    args = parser.parse_args()
    torch.set_num_threads(3)
    torch.manual_seed(295)
    train = generate(TRAIN, TRAIN_NAMES, TRAIN_CONTEXT, 74, 22)
    if args.prior_supervision:
        prior = json.loads(args.prior_supervision.read_bytes())["train"]
        rng = random.Random(212)
        for label in (0, 1, 2):
            eligible = [row for row in prior if row[1] == label]
            train.extend(rng.sample(eligible, min(95, len(eligible))))
    else:
        released = Path(__file__).with_name("quantity-intent-supervision.json")
        train.extend(json.loads(released.read_bytes())["train"])
    dev = generate(DEV, DEV_NAMES, DEV_CONTEXT, 833, 13)
    print(json.dumps({"training": len(train), "dev": len(dev)}), flush=True)
    encoder = LocalEncoder(args.base)
    train, dev = encode(train, encoder), encode(dev, encoder)
    print("features ready", flush=True)
    model = make_head(torch, len(QUANTITY_LABELS))
    state = torch.load(args.initialize, map_location="cpu", weights_only=True)["weights"]
    seed = model.state_dict()
    for name, value in state.items():
        if name.startswith("intent."):
            seed[name][:len(value)] = value
            seed[name][len(value):] = value[0] + torch.randn_like(seed[name][len(value):]) * .04
        else:
            seed[name] = value
    model.load_state_dict(seed)
    optimizer = torch.optim.AdamW(model.parameters(), lr=.002)
    best = float('-inf')
    for epoch in range(args.epochs):
        random.Random(27 + epoch).shuffle(train)
        model.train()
        for _, features, length, labels, tags, bounds in batches(train):
            optimizer.zero_grad()
            intent, spans, pointers = model(features, length)
            positive = labels.ne(0)
            loss = F.cross_entropy(intent, labels)
            if positive.any():
                loss += .55 * F.cross_entropy(spans[positive].transpose(1, 2), tags[positive])
                loss += .9 * F.cross_entropy(pointers[positive], bounds[positive])
            loss.backward()
            optimizer.step()
        result = assess(model.eval(), dev)
        print(json.dumps({"epoch": epoch + 1, **result}), flush=True)
        score = sum(result['correct'].get(k, 0) + result['object'].get(k, 0) for k in range(1, 6))
        score -= 3 * sum(result['predicted'].get(k, 0) - result['correct'].get(k, 0) for k in range(1, 6))
        if score > best:
            best = score
            torch.save({"version": 1, "labels": QUANTITY_LABELS, "weights": model.state_dict(), "dev": result}, args.output)


if __name__ == "__main__":
    main()
