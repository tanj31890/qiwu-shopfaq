import argparse
from pathlib import Path
import json
import torch
from transformers import AutoModel, AutoTokenizer

torch.set_num_threads(2)
parser = argparse.ArgumentParser(description="从初轮意图头复现封稿权重")
parser.add_argument("output",type=Path)
args = parser.parse_args()
root = Path(__file__).resolve().parents[2] / "商城系统/models/bge-small-zh-dialogue"
config = json.loads(Path(__file__).with_name("初轮意图头.json").read_bytes())
labels = config["labels"]
rows = config["training_rows"]
additional = {
    "recent": [
        "我发给您的最新一句能照实读出来吗",
        "聊天里我传给你的最新那条文字是什么",
        "麻烦把我发送的最近一条消息一字一句读出",
        "你收到的我最后一条留言具体写了什么",
        "你刚收到我的哪句话，照着原文读",
        "可否将我对你说的最近一句重复给我",
        "请读回上一轮由我向你发出的消息",
        "念一念刚才你收到的那段我的发言",
        "刚才发送给你的我的那句话，请引用原文",
        "我方最后发出的消息，可以照字复述吗",
        "前一封我给你的留言请按字念出来",
        "你能读出我刚发过去的那行字吗",
        "请复读我向客服发送的紧邻上一条记录",
        "你收到我的前一条话，原句是什么",
    ],
    "assistant": [
        "你上一条发给我的话，请照原文朗读",
        "把你刚才发我的文字一字一句读出",
        "你传给我的最新一条消息具体写什么",
        "我收到的客服最后一句回话能照实读出来吗",
        "我刚收到你的哪句话，请照着原文读",
        "请读回上一轮你向我发送的消息",
        "你向买家发出的最后一条内容请按字复述",
        "念一念刚刚我收到的那一段你的发言",
        "刚才你发送给我的那句话，请引用原文",
        "客服先前发我的原答请完整朗读",
    ],
    "older": [
        "能把我发给你的倒数第二条留言照念吗",
        "最初你收到的我的话照字读一下",
        "请读出我刚进来发给你的那条留言",
        "我给你发过的第七条留言请逐字复读",
    ],
    "recheck": [
        "我发给你的上一条咨询请用新资料再核算",
        "能否重新办理我向你提出的最后一个诉求",
        "请再用订单信息核实最近我告诉你的问题",
        "依据之前我给你的那行字再做一次核验",
    ],
    "business": [
        "把说明书给顾客的上一条安全警告原样读出",
        "请把订单最近一条物流更新原样念一遍",
        "型号变更通知的最后一句原文可以读一下吗",
        "此前提交给售后的那个运单号是什么",
        "请读一遍上次买的灯的标签",
        "之前聊的折叠尺寸现在有没有变",
        "把上一问放一放，这款灯罩具体是什么颜色",
        "我刚给你发过的问题先跳过，这灯还有货吗",
        "我上一条问的是灯，请问调光的档位有几个",
        "我刚才发的那条暂时跳过，这张订单的收件地址是什么",
        "不用管之前发给你的问题，这个包裹从哪寄出的",
        "暂时搁置我发给你的消息，麻烦核对一下发货仓库",
    ],
}
role_pairs = [
    ("请把上一条我发给你的话原样念一遍", "请把上一条你发给我的话原样念一遍"),
    ("照着读一下你接收到的那句话，是我写的", "照着读一下我接收到的那句话，是你写的"),
    ("把你刚刚接到的那句我打的字复述一下", "把我刚刚接到的那句你打的字复述一下"),
    ("复述一遍你上次收到的我写的那段话", "复述一遍我上次收到的你写的那段话"),
    ("请把前一条我给您发的消息一字不漏地说出来", "请把前一条您给我发的消息一字不漏地说出来"),
    ("上一条发给你的话是我写的，请念完整", "上一条发给我的话是你写的，请念完整"),
    ("把我发给你的前一个句子原样复读一下", "把你发给我的前一个句子原样复读一下"),
    ("把我给你的那句话照本宣科朗读一次", "把你给我的那句话照本宣科朗读一次"),
    ("我发出给你的上一句，请照原文念一下", "你发出给我的上一句，请照原文念一下"),
    ("原样念出由我发给您的前一条话", "原样念出由您发给我的前一条话"),
    ("请转述紧接着这条之前我发你的那段话，保留原字", "请转述紧接着这条之前你发我的那段话，保留原字"),
    ("请把上回我给你说的话照样重复一遍", "请把上回你给我说的话照样重复一遍"),
    ("前面你收到我写的话，照着念出来", "前面我收到你写的话，照着念出来"),
    ("复述最后一次我发送给你的话，一个字也别改", "复述最后一次你发送给我的话，一个字也别改"),
    ("请引用刚刚我给你发的完整文本", "请引用刚刚你给我发的完整文本"),
    ("你收到的上一条我的发言，按原样念一下", "我收到的上一条你的发言，按原样念一下"),
]
additional["recent"].extend(pair[0] for pair in role_pairs)
additional["assistant"].extend(pair[1] for pair in role_pairs)
held = {
    "recent": [
        "上个问题是什么",
        "我刚刚打的那句话原样念一下",
        "紧挨这句之前发出去的那句，你读一遍。",
        "挨着这句前头我打的那句话，能给我照念吗？",
        "我上一条发的啥？",
        "复读一下你接到的那条我写的话吧",
        "上面那条是我发的，照着读给我听",
        "上一封给你的留言是我写的哪句话，照原样读",
    ],
    "assistant": [
        "原封不动再说一遍你上条回答",
        "我收到你上一条说的是什么，原文读一下",
    ],
    "older": [
        "往上数第三条，轮到我说的时候写的原文是啥？",
        "第四个问题是什么",
        "请把第二条我发给你的话原样念一遍",
    ],
    "recheck": [
        "上一个问题能重新查一次吗",
        "第二次问折叠尺寸那条重新答一下。",
        "再看看我给你的最新那个问题，按订单核一下",
    ],
    "business": [
        "上个问题先放着，这灯的灯罩什么颜色？",
        "把聊天记录里上个尺寸问题的第二项单独拎出来",
        "把刚刚说的那个价格问题按原文找出来",
        "上一个版本的灯柱是什么木头？",
        "这灯下一档亮度是多少",
        "把最新的一条物流短信原文读一遍",
        "上一条我发给你的问题先不管，请告诉我发货地是哪里",
        "把售后给我的上一个运单号码念一遍",
    ],
}
training = [(label, q) for label in labels for q in rows[label] + additional[label]]
validation = [(label, q) for label in labels for q in held[label]]
assert not (set(q for _, q in training) & set(q for _,q in validation))
all_rows = training + validation
tokenizer = AutoTokenizer.from_pretrained(root, local_files_only=True)
encoder = AutoModel.from_pretrained(root, local_files_only=True, use_safetensors=True).eval()
with torch.no_grad():
    embeddings = torch.cat([
        torch.nn.functional.normalize(encoder(**tokenizer([q for _, q in all_rows[i:i+16]], padding=True, truncation=True, max_length=112, return_tensors="pt")).last_hidden_state[:, 0], dim=-1)
        for i in range(0, len(all_rows), 16)
    ])
features = (embeddings - torch.tensor(config["center"])) * config["scale"]
targets = torch.tensor([labels.index(label) for label, _ in all_rows])
n = len(training)
base_w = torch.tensor(config["weight"])
base_b = torch.tensor(config["bias"])
orig_logits = features @ base_w.T + base_b
def passed(logits):
    val, idx = logits.softmax(-1).topk(2)
    return (idx[:, 0] == 0) & (val[:, 0] >= .42) & ((val[:, 0] - val[:, 1]) >= .09)
expected = targets == 0
def report(tag, logits):
    changed = passed(logits)
    bad = (expected != changed).nonzero()[:, 0].tolist()
    print(tag, "train", sum(i < n for i in bad), "held", sum(i >= n for i in bad), flush=True)
    for i in bad:
        if i >= n or all_rows[i][1] in rows[all_rows[i][0]]:
            print(all_rows[i], logits[i].softmax(-1).tolist(), flush=True)
    return bad
report("baseline", orig_logits)
for damp in (0.008,):
    head = torch.nn.Linear(features.shape[1], len(labels))
    with torch.no_grad():
        head.weight.copy_(base_w)
        head.bias.copy_(base_b)
    optim = torch.optim.LBFGS(head.parameters(), max_iter=200, line_search_fn="strong_wolfe")
    weights = torch.tensor([24.0 if q in role_pairs[0] else 5.0 if any(q in pair for pair in role_pairs) else 3.0 if q in additional[label] else 1.0 for label, q in training])
    def closure():
        optim.zero_grad()
        logits = head(features[:n])
        loss = (torch.nn.functional.cross_entropy(logits, targets[:n], reduction="none") * weights).mean()
        old = weights == 1
        loss = loss + 0.8 * (logits[old] - orig_logits[:n][old]).square().mean()
        loss = loss + damp * ((head.weight - base_w).square().sum() + (head.bias - base_b).square().sum())
        loss.backward()
        return loss
    optim.step(closure)
    with torch.no_grad():
        logits = head(features)
        bad = report(damp, logits)
        print({q: logits[training.index((label, q))].softmax(-1).tolist() for label, q in [("recent", role_pairs[0][0]), ("assistant", role_pairs[0][1])]}, flush=True)
        if not any(i >= n for i in bad) and training.index(("recent", "请把上一条我发给你的话原样念一遍")) not in bad and not any(i < n and all_rows[i][1] in rows[all_rows[i][0]] and passed(orig_logits)[i] == expected[i] for i in bad):
            config["training_rows"] = {label: rows[label] + additional[label] for label in labels}
            config["weight"] = head.weight.tolist()
            config["bias"] = head.bias.tolist()
            with args.output.open("x",encoding="utf-8") as output:
                json.dump(config,output,ensure_ascii=False,separators=(",", ":"))
                output.write("\n")
            break

else:
    raise RuntimeError('本次训练未通过回归检查')
