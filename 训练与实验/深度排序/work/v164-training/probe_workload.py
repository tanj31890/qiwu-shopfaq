"""Measure an actual 24-group update at each candidate microbatch size."""

import random
import time


def pick_rows(rows, cards, args, use_null):
    def stress_key(row):
        question, ids, gold, task = row
        count = min(len(ids),args.negatives+len(gold)) if args.negatives else len(ids)
        estimated_length = max(len(cards[item]) for item in ids)+len(question)
        return count+use_null(task),estimated_length

    seed = random.Random(args.seed)
    size = min(args.batch,len(rows))
    return seed.sample(rows,size), sorted(rows,key=stress_key,reverse=True)[:size]


def run(engine,args):
    torch = engine.torch
    info = engine.preflight(args)
    cards = engine.catalogue(args.data)
    rows = engine.prepare(args.data/'train.jsonl',cards)
    normal, stress = pick_rows(rows,cards,args,engine.use_null)
    tokenizer = engine.AutoTokenizer.from_pretrained(args.base,local_files_only=True)
    model = engine.model_for(args.base,args.rank,args.device)
    if args.init:
        warm = torch.load(args.init,map_location='cpu',weights_only=True)
        if warm['config']['base']!=engine.metadata(args.base) or warm['config']['rank']!=args.rank:
            raise ValueError('Unexpected warm start during device profiling')
        engine.set_peft_model_state_dict(model,warm['model'])
    optimizer = torch.optim.AdamW((p for p in model.parameters() if p.requires_grad),lr=args.lr)
    model.train()
    cuda = args.device=='cuda'

    def update(groups):
        total_weight = sum(engine.weight(row[3]) for row in groups)
        rng = random.Random(args.seed)
        count = 0
        start = time.perf_counter()
        optimizer.zero_grad(set_to_none=True)
        for offset in range(0,len(groups),args.microbatch):
            block = groups[offset:offset+args.microbatch]
            inputs,targets,sizes = engine.stack(block,cards,tokenizer,args,rng)
            logits = engine.logits(model,inputs,args).split(sizes)
            weights = torch.tensor([engine.weight(row[3]) for row in block],device=args.device)
            loss = engine.group_loss(logits,targets,weights)*(weights.sum()/total_weight)
            if not torch.isfinite(loss):
                raise RuntimeError('Nonfinite loss during device profiling')
            loss.backward()
            count += sum(sizes)
        torch.nn.utils.clip_grad_norm_(model.parameters(),1.)
        optimizer.step()
        if cuda:
            torch.cuda.synchronize()
        return count,time.perf_counter()-start

    if cuda:
        torch.cuda.reset_peak_memory_stats()
    update(normal)
    measured = [update(normal) for _ in range(3)]
    stress_pairs,_ = update(stress)
    report = dict(info,effective_batch=len(normal),microbatch=args.microbatch,
                  benchmark_pairs=sum(p for p,_ in measured),stress_pairs=stress_pairs,
                  pairs_per_second=sum(p for p,_ in measured)/sum(t for _,t in measured),
                  peak_reserved=torch.cuda.max_memory_reserved() if cuda else None,
                  peak_allocated=torch.cuda.max_memory_allocated() if cuda else None)
    if args.report:
        engine.write_report(args.report,report)
    print(engine.json.dumps(report),flush=True)
