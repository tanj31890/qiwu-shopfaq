"""Single-card grouped reranker training; run with --help for the CLI."""

import argparse
import datetime as dt
import importlib.metadata
import json
import math
import os
import platform
import random
import signal
import time
import uuid
from pathlib import Path

os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")

import numpy as np
import torch
from torch import nn

from train_support import (Checkpoints, capture_rng, digest, file_sha, read_json,
                           restore_rng, run_lock, write_json)


BASE_MODEL = "BAAI/bge-reranker-v2-m3"
REVISION = "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e"
CLARIFY_CARD = "目前无法确定顾客所指的商品、版本或适用条件，需要先请顾客澄清。"


def args_from_cli():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    p.add_argument("--train", type=Path, required=True, help="Training query-group JSONL")
    p.add_argument("--dev", type=Path, required=True, help="Development query-group JSONL")
    p.add_argument("--run-root", type=Path, required=True, help="Isolated persistent directory; matching runs resume automatically")
    p.add_argument("--export", type=Path, help="Best-model generation directory; default is RUN_ROOT/export")
    p.add_argument("--device", choices=("cpu", "cuda"), required=True)
    p.add_argument("--tiny", action="store_true", help="Offline test scorer with the real training and checkpoint path")
    p.add_argument("--model-dir", type=Path, help="Local snapshot of the pinned BGE base weights and tokenizer")
    p.add_argument("--epochs", type=int, default=2)
    p.add_argument("--batch-size", type=int, default=16, help="Query groups per optimizer update")
    p.add_argument("--microbatch", type=int, default=2, help="Query groups per forward/backward")
    p.add_argument("--max-length", type=int, default=512, help="Maximum tokens for the query and passage together")
    p.add_argument("--lr", type=float, default=1e-5)
    p.add_argument("--seed", type=int, default=17)
    p.add_argument("--eval-every", type=int, default=100, help="Evaluate and checkpoint after this many optimizer updates")
    p.add_argument("--selection-metric", choices=("ndcg-at-10", "all-evidence-at-3", "safe-source-at-1", "safe-action-at-1"), default="ndcg-at-10",
                   help="Primary metric for retaining the best export")
    p.add_argument("--save-every", type=int, default=50)
    p.add_argument("--cpu-threads", type=int, default=1)
    p.add_argument("--stop-after-step", type=int, help="Gracefully return after this absolute optimizer step")
    p.add_argument("--stop-at", help="Timezone-aware ISO 8601 deadline to cease starting updates; reserve export time separately")
    a = p.parse_args()
    for name in ("epochs", "batch_size", "microbatch", "max_length", "eval_every", "save_every", "cpu_threads"):
        if getattr(a, name) < 1:
            p.error(name + " must be positive")
    if a.microbatch > a.batch_size or a.max_length < 4:
        p.error("Require microbatch <= batch-size and max-length >= 4")
    if not math.isfinite(a.lr) or a.lr <= 0 or not 0 <= a.seed < 2**32:
        p.error("Require a positive finite learning rate and a 32-bit unsigned seed")
    if a.stop_after_step is not None and a.stop_after_step < 0:
        p.error("stop-after-step must be nonnegative")
    if a.device == "cuda" and (a.tiny or not a.stop_at or not a.model_dir):
        p.error("CUDA requires --model-dir and --stop-at; --tiny runs on CPU")
    if not a.tiny and not a.model_dir:
        p.error("Supply --model-dir for a real model")
    if a.stop_at:
        try:
            until = dt.datetime.fromisoformat(a.stop_at.replace("Z", "+00:00"))
            if until.utcoffset() is None:
                raise ValueError()
            a.deadline = until.timestamp()
        except ValueError:
            p.error("--stop-at requires an ISO datetime with timezone")
    else:
        a.deadline = math.inf
    a.run_root = a.run_root.resolve()
    a.export = (a.export or a.run_root / "export").resolve()
    if a.export == a.run_root or a.export.is_relative_to(a.run_root / "checkpoints"):
        p.error("Export and training checkpoint directories must be distinct")
    return a


def load_groups(path):
    result = []
    seen = set()
    with path.open(encoding="utf-8-sig") as data:
        for line_no, line in enumerate(data, 1):
            if not line.strip():
                continue
            row = json.loads(line)
            try:
                key, query, positive, negative = (row[k] for k in ("id", "query", "positive", "negative"))
                if not isinstance(key, str) or not key.strip() or key in seen:
                    raise ValueError("missing or duplicate string id")
                if not isinstance(query, str) or not query.strip():
                    raise ValueError("empty query")
                if not all(isinstance(x, list) and x for x in (positive, negative)):
                    raise ValueError("need nonempty positive and negative lists")
                passages = positive + negative
                if not all(isinstance(x, str) and x.strip() for x in passages):
                    raise ValueError("empty passage")
                if len({" ".join(x.split()) for x in passages}) != len(passages):
                    raise ValueError("duplicate candidate or positive/negative conflict")
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"{path}:{line_no}: {exc}") from exc
            seen.add(key)
            if "positive_ids" in row or "negative_ids" in row:
                left, right = row.get("positive_ids"), row.get("negative_ids")
                if (not isinstance(left, list) or not isinstance(right, list)
                        or len(left) != len(positive) or len(right) != len(negative)
                        or not all(isinstance(candidate, str) and candidate.strip() for candidate in left + right)
                        or len(set(left + right)) != len(passages)):
                    raise ValueError(f"{path}:{line_no}: invalid candidate IDs")
                keys = left + right
            else:
                keys = passages
            # The paired evaluation uses the same candidate IDs to resolve tied logits.
            order = sorted(range(len(passages)), key=lambda i: (digest([key, keys[i]]), keys[i]))
            candidates = [(passages[i], i < len(positive)) for i in order]
            result.append((key, query, candidates))
    if not result:
        raise ValueError(f"No groups in {path}")
    return result


class TinyScorer(nn.Module):
    def __init__(self):
        super().__init__()
        self.embedding = nn.Embedding(259, 12, padding_idx=0)
        self.head = nn.Sequential(nn.Linear(12, 12), nn.Tanh(), nn.Dropout(0.1), nn.Linear(12, 1))

    def forward(self, input_ids, attention_mask):
        hidden = self.embedding(input_ids)
        pooled = (hidden * attention_mask.unsqueeze(-1)).sum(1) / attention_mask.sum(1, keepdim=True)
        return self.head(pooled)


class Scorer:
    def __init__(self, args):
        self.args = args
        if args.tiny:
            self.model = TinyScorer()
        else:
            from transformers import AutoModelForSequenceClassification, AutoTokenizer
            self.tokenizer = AutoTokenizer.from_pretrained(str(args.model_dir), local_files_only=True, trust_remote_code=False)
            self.model, info = AutoModelForSequenceClassification.from_pretrained(
                str(args.model_dir), local_files_only=True, trust_remote_code=False, output_loading_info=True)
            keys = set(dict(self.model.named_parameters()))
            if set(info["missing_keys"]) & keys or info.get("mismatched_keys") or info.get("error_msgs"):
                raise ValueError(f"Incomplete base parameters: {info}")
            if self.model.config.model_type != "xlm-roberta" or self.model.config.num_labels != 1:
                raise ValueError("Expected the BGE XLM-R scalar classification head")
        self.model.float().to(args.device)

    def batch(self, groups):
        pairs = [(query, passage) for _, query, candidates in groups for passage, _ in candidates]
        if self.args.tiny:
            seqs = [[1] + [b + 3 for b in (q + "\x00" + p).encode("utf-8")][:self.args.max_length - 2] + [2]
                    for q, p in pairs]
            padded = torch.nn.utils.rnn.pad_sequence([torch.tensor(s, dtype=torch.long) for s in seqs],
                                                     batch_first=True, padding_value=0)
            inputs = dict(input_ids=padded, attention_mask=(padded != 0).long())
        else:
            inputs = self.tokenizer(pairs, padding=True, truncation=True, max_length=self.args.max_length,
                                    return_tensors="pt")
        tokens = int(inputs["attention_mask"].sum().item())
        inputs = {k: v.to(self.args.device) for k, v in inputs.items()}
        with torch.autocast(device_type=self.args.device, dtype=torch.bfloat16, enabled=self.args.device == "cuda"):
            output = self.model(**inputs)
            logits = output if self.args.tiny else output.logits
        sizes = [len(candidates) for _, _, candidates in groups]
        return logits.reshape(-1).float().split(sizes), tokens

    def export(self, stage):
        if self.args.tiny:
            torch.save(self.model.state_dict(), stage / "tiny.pt")
        else:
            self.model.save_pretrained(str(stage), safe_serialization=True)
            self.tokenizer.save_pretrained(str(stage))


def positive_mask(group, device):
    return torch.tensor([positive for _, positive in group[2]], dtype=torch.bool, device=device)


def loss_sum(groups, scores):
    losses = []
    for group, logits in zip(groups, scores):
        positives = positive_mask(group, logits.device)
        # Rank every supporting document above the negatives without pitting the
        # supporting documents against one another.
        negative_pool = torch.logsumexp(logits[~positives], dim=0)
        losses.append(nn.functional.softplus(negative_pool - logits[positives]).mean())
    return torch.stack(losses).sum()


@torch.no_grad()
def evaluate(scorer, groups, microbatch, safety=False, actions=False):
    scorer.model.eval()
    mrr, ndcg, loss, complete_at_3 = 0., 0., 0., 0
    if safety or actions:
        from bge_field_shadow import EMPTY_CARD
    false_sources, right_facts, right_empty = 0, 0, 0
    action_counts = dict.fromkeys(("correct_evidence", "correct_uncovered", "correct_clarify", "wrong_evidence",
                                   "wrong_uncovered", "wrong_clarify", "wanted_evidence", "wanted_uncovered",
                                   "wanted_clarify"), 0)
    if actions:
        sentinels = {EMPTY_CARD: "uncovered", CLARIFY_CARD: "clarify"}
    for start in range(0, len(groups), microbatch):
        batch = groups[start:start + microbatch]
        scores, _ = scorer.batch(batch)
        loss += float(loss_sum(batch, scores))
        for group, values in zip(batch, scores):
            ranks = sorted(range(len(values)), key=values.detach().cpu().tolist().__getitem__, reverse=True)[:10]
            relevant = [rank for rank, index in enumerate(ranks, 1) if group[2][index][1]]
            mrr += 1. / relevant[0] if relevant else 0.
            positive_count = sum(positive for _, positive in group[2])
            if safety:
                if positive_count != 1 or sum(text == EMPTY_CARD for text, _ in group[2]) != 1:
                    raise ValueError(f"safe-source-at-1 needs one target and one abstention card: {group[0]}")
                text, correct = group[2][ranks[0]]
                false_sources += not correct and text != EMPTY_CARD
                right_facts += correct and text != EMPTY_CARD
                right_empty += correct and text == EMPTY_CARD
            if actions:
                cards = group[2]
                present = {text for text, _ in cards}
                targets = {sentinels.get(text, "evidence") for text, positive in cards if positive}
                if len(targets) != 1 or not sentinels.keys() < present:
                    raise ValueError(f"safe-action-at-1 needs one target action and both abstention cards: {group[0]}")
                text, correct = cards[ranks[0]]
                action = sentinels.get(text, "evidence")
                action_counts[("correct_" if correct else "wrong_") + action] += 1
                action_counts["wanted_" + next(iter(targets))] += 1
            complete_at_3 += sum(rank <= 3 for rank in relevant) == positive_count
            ideal = min(10, positive_count)
            ndcg += sum(1 / math.log2(i + 1) for i in relevant) / sum(1 / math.log2(i + 1) for i in range(1, ideal + 1))
    metrics = {"mrr_at_10": mrr / len(groups), "ndcg_at_10": ndcg / len(groups), "loss": loss / len(groups),
               "all_evidence_at_3": complete_at_3 / len(groups)}
    if safety:
        metrics.update(false_sources_at_1=false_sources, correct_facts_at_1=right_facts, correct_empty_at_1=right_empty)
    if actions:
        metrics.update(action_counts)
    if not all(math.isfinite(x) for x in metrics.values()):
        raise FloatingPointError("Nonfinite development scores")
    return metrics


def selection(metrics, primary, reference=None):
    secondary = (metrics["ndcg_at_10"], metrics["mrr_at_10"], -metrics["loss"])
    if primary == "safe-action-at-1":
        measured = ("evidence", "uncovered", "clarify")
        eligible = (metrics["wrong_evidence"] <= reference["wrong_evidence"]
                    and all(metrics["correct_" + a] >= reference["correct_" + a] for a in measured))
        return (eligible, -metrics["wrong_evidence"], sum(metrics["correct_" + a] for a in measured), *secondary)
    if primary == "safe-source-at-1":
        baseline = reference
        eligible = (metrics["false_sources_at_1"] <= baseline["false_sources_at_1"]
                    and metrics["correct_facts_at_1"] >= baseline["correct_facts_at_1"]
                    and metrics["correct_empty_at_1"] >= baseline["correct_empty_at_1"])
        return (eligible, -metrics["false_sources_at_1"],
                metrics["correct_facts_at_1"] + metrics["correct_empty_at_1"], *secondary)
    return (metrics["all_evidence_at_3"], *secondary) if primary == "all-evidence-at-3" else secondary


def base_identity(args):
    if args.tiny:
        return {"architecture": "cpu-tiny-v1"}
    folder = args.model_dir.resolve(strict=True)
    if not folder.is_dir():
        raise ValueError("--model-dir must be a directory")
    # HF hub snapshots encode their immutable revision in the directory name.
    # HF local-dir downloads instead have per-file .metadata with the commit on line one.
    weights = sorted(folder.glob("*.safetensors")) or sorted(folder.glob("pytorch_model*.bin"))
    required = [folder / "config.json"] + weights
    if not weights:
        raise ValueError("Missing local pretrained weights")
    extra = sorted(p for p in folder.iterdir() if p.is_file() and (
        p.name.endswith((".model", ".index.json")) or p.name in {"tokenizer.json", "tokenizer_config.json", "special_tokens_map.json", "added_tokens.json"}))
    included = required + extra
    if folder.name != REVISION:
        for file in included:
            meta = folder / ".cache" / "huggingface" / "download" / (file.name + ".metadata")
            if not meta.is_file() or meta.read_text(encoding="utf-8").splitlines()[:1] != [REVISION]:
                raise ValueError(f"Cannot establish pinned revision for {file.name}; use a snapshot directory named {REVISION} or its Hub local-dir metadata")
    return {"model": BASE_MODEL, "revision": REVISION, "files": {p.name: file_sha(p) for p in included}}


def training_config(a, base, count):
    settings = {k: getattr(a, k) for k in ("epochs", "batch_size", "microbatch", "max_length", "lr", "seed",
                                           "device", "tiny", "eval_every", "cpu_threads", "selection_metric")}
    config = {"format": 2, "base": base, "settings": settings, "train_sha256": file_sha(a.train),
              "dev_sha256": file_sha(a.dev), "training_groups": count,
              "code": {name: file_sha(Path(__file__).with_name(name)) for name in ("train.py", "train_support.py")},
              "python": platform.python_version(), "torch": str(torch.__version__), "numpy": np.__version__}
    if not a.tiny:
        config["transformers"] = importlib.metadata.version("transformers")
        config["tokenizers"] = importlib.metadata.version("tokenizers")
    if a.device == "cuda":
        config.update(cuda=str(torch.version.cuda), gpu=torch.cuda.get_device_name(0))
    return config


def run(a, interrupted):
    if time.time() >= a.deadline:
        raise RuntimeError("Deadline already reached")
    torch.set_num_threads(a.cpu_threads)
    random.seed(a.seed)
    np.random.seed(a.seed)
    # Seed CPU independently. The tiny validation path needs no GPU access.
    torch.random.default_generator.manual_seed(a.seed)
    torch.use_deterministic_algorithms(True)
    if a.device == "cuda":
        if not torch.cuda.is_available() or torch.cuda.device_count() != 1 or not torch.cuda.is_bf16_supported():
            raise RuntimeError("Expose exactly one allocated BF16-capable CUDA card")
        torch.cuda.manual_seed(a.seed)
    train, dev = load_groups(a.train), load_groups(a.dev)
    if {g[0] for g in train}.intersection(g[0] for g in dev):
        raise ValueError("Training and development IDs overlap")
    config = training_config(a, base_identity(a), len(train))
    fingerprint = digest(config)
    meta = a.run_root / "run.json"
    if meta.exists():
        stored = read_json(meta)
        if stored["fingerprint"] != fingerprint:
            raise ValueError("Training/data/model/implementation fingerprint changed; use a new run")
        run_id = stored["run_id"]
    else:
        run_id = uuid.uuid4().hex
        write_json(meta, {"run_id": run_id, "fingerprint": fingerprint, "config": config})
    ckpt = Checkpoints(a.run_root, a.export, fingerprint, run_id)
    scorer = Scorer(a)
    optimizer = torch.optim.AdamW(scorer.model.parameters(), lr=a.lr, foreach=False)
    per_epoch = math.ceil(len(train) / a.batch_size)
    total = a.epochs * per_epoch
    schedule = torch.optim.lr_scheduler.LambdaLR(optimizer, lambda step: max(0., 1. - step / total))
    state, fallbacks = ckpt.load()
    step, best, trace, last_ids = 0, None, digest([]), []
    if state:
        scorer.model.load_state_dict(state["model"])
        optimizer.load_state_dict(state["optimizer"])
        schedule.load_state_dict(state["scheduler"])
        step, best, trace, last_ids = state["step"], state["best"], state["order_sha256"], state["last_ids"]
        restore_rng(state["rng"])
        del state
    def save():
        ckpt.save(dict(step=step, cursor={"epoch": step // per_epoch, "batch": step % per_epoch},
                       model=scorer.model.state_dict(), optimizer=optimizer.state_dict(),
                       scheduler=schedule.state_dict(), rng=capture_rng(a.device == "cuda"),
                       order_sha256=trace, last_ids=last_ids, fingerprint=fingerprint, best=best))

    def stop_due():
        return interrupted[0] or time.time() >= a.deadline or (a.stop_after_step is not None and step >= a.stop_after_step)

    evaluations = a.run_root / "development"
    evaluations.mkdir(exist_ok=True)

    def record_evaluation(metrics):
        report = {"dev_step": step, **metrics, "best_step": best["step"], "selection_metric": a.selection_metric}
        write_json(evaluations / f"step-{step:08d}.json", report)
        print(json.dumps(report), flush=True)

    safety = a.selection_metric == "safe-source-at-1"
    actions = a.selection_metric == "safe-action-at-1"
    if best is None:
        metrics = evaluate(scorer, dev, a.microbatch, safety, actions)
        best = ckpt.save_best(0, metrics, scorer.export)
        save()
        record_evaluation(metrics)
    reference = None
    if safety or actions:
        base_report = evaluations / "step-00000000.json"
        if best["step"] == 0 and not base_report.exists():
            write_json(base_report, {"dev_step": 0, **best["metrics"], "best_step": 0,
                                     "selection_metric": a.selection_metric})
        reference = read_json(base_report)
    current_epoch = None
    last_log = None
    while step < total and not stop_due():
        epoch, batch_index = divmod(step, per_epoch)
        if epoch != current_epoch:
            order = list(range(len(train)))
            random.Random((a.seed << 32) + epoch).shuffle(order)
            current_epoch = epoch
        start = batch_index * a.batch_size
        groups = [train[i] for i in order[start:start + a.batch_size]]
        scorer.model.train()
        optimizer.zero_grad(set_to_none=True)
        if a.device == "cuda":
            torch.cuda.reset_peak_memory_stats()
        began = time.perf_counter_ns()
        token_count, sum_loss = 0, 0.
        for offset in range(0, len(groups), a.microbatch):
            subgroups = groups[offset:offset + a.microbatch]
            scores, tokens = scorer.batch(subgroups)
            loss = loss_sum(subgroups, scores) / len(groups)
            if not torch.isfinite(loss).item():
                raise FloatingPointError("Nonfinite training loss")
            loss.backward()
            sum_loss += loss.item()
            token_count += tokens
        torch.nn.utils.clip_grad_norm_(scorer.model.parameters(), 1., error_if_nonfinite=True)
        optimizer.step()
        schedule.step()
        optimizer.zero_grad(set_to_none=True)
        if a.device == "cuda":
            torch.cuda.synchronize()
        seconds = max(time.perf_counter_ns() - began, 1) / 1e9
        step += 1
        last_ids = [g[0] for g in groups]
        trace = digest([trace, last_ids])
        last_log = {"step": step, "total_steps": total, "loss": sum_loss, "groups_s": len(groups) / seconds,
                    "nonpad_tokens_s": token_count / seconds, "update_seconds": seconds,
                    "peak_allocated_bytes": torch.cuda.max_memory_allocated() if a.device == "cuda" else 0,
                    "peak_reserved_bytes": torch.cuda.max_memory_reserved() if a.device == "cuda" else 0}
        print(json.dumps(last_log, ensure_ascii=False), flush=True)
        due_eval = step % a.eval_every == 0 or step == total
        if due_eval:
            metrics = evaluate(scorer, dev, a.microbatch, safety, actions)
            if selection(metrics, a.selection_metric, reference) > selection(best["metrics"], a.selection_metric, reference):
                best = ckpt.save_best(step, metrics, scorer.export)
            record_evaluation(metrics)
        if due_eval or step % a.save_every == 0 or stop_due():
            save()
    save()
    result = {"status": "complete" if step == total else "stopped", "step": step, "total_steps": total,
              "best": best, "best_model_dir": str(a.export / best["directory"]), "fingerprint": fingerprint,
              "order_sha256": trace, "last_ids": last_ids, "next_lr": optimizer.param_groups[0]["lr"],
              "recovery_warnings": fallbacks, "last_update": last_log}
    write_json(a.run_root / "result.json", result)
    print(json.dumps(result, ensure_ascii=False), flush=True)


def main():
    args = args_from_cli()
    interrupted = [False]
    def stop(signum, frame):
        interrupted[0] = True
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, stop)
    with run_lock(args.run_root):
        run(args, interrupted)


if __name__ == "__main__":
    main()
