"""Shared Transformers model loader for frozen-head and LoRA comparisons."""
import json
from pathlib import Path

import torch
from transformers import AutoConfig, AutoModelForSequenceClassification, AutoTokenizer

from protocol import LABELS, digest


BACKBONES = {
    'xlm-roberta': ('classifier', ['query', 'value']),
    'qwen3': ('score', ['q_proj', 'k_proj', 'v_proj', 'o_proj', 'gate_proj', 'up_proj', 'down_proj']),
}


def inventory(path):
    path = Path(path).resolve(strict=True)
    files = {p.name: {'bytes': p.stat().st_size, 'sha256': digest(p)} for p in sorted(path.iterdir())
             if p.is_file() and (p.suffix in {'.json', '.model', '.txt', '.safetensors'} and p.name != 'README.md')}
    if 'config.json' not in files or not any(name.endswith('.safetensors') for name in files):
        raise ValueError('Local model requires config and safetensors weights')
    index = path / 'model.safetensors.index.json'
    if index.is_file() and set(json.loads(index.read_bytes())['weight_map'].values()) - set(files):
        raise ValueError('Incomplete local weight shards')
    return files


def build(path, mode, device):
    options = dict(local_files_only=True, trust_remote_code=False)
    config = AutoConfig.from_pretrained(path, **options)
    if config.model_type not in BACKBONES:
        raise ValueError(f'Unsupported encoder: {config.model_type}')
    head, targets = BACKBONES[config.model_type]
    tokenizer = AutoTokenizer.from_pretrained(path, **options)
    tokenizer.truncation_side = 'left'
    tokenizer.padding_side = 'right'
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token
    config.pad_token_id = tokenizer.pad_token_id
    config.num_labels = len(LABELS)
    config.use_cache = False
    dtype = torch.bfloat16 if device.type == 'cuda' else torch.float32
    model = AutoModelForSequenceClassification.from_pretrained(path, config=config, torch_dtype=dtype,
              use_safetensors=True, ignore_mismatched_sizes=True, attn_implementation='sdpa', **options)
    if mode == 'lora':
        from peft import LoraConfig, TaskType, get_peft_model
        model = get_peft_model(model, LoraConfig(task_type=TaskType.SEQ_CLS, target_modules=targets,
                               modules_to_save=[head], r=16, lora_alpha=32, lora_dropout=.05))
    else:
        model.requires_grad_(False)
        getattr(model, head).requires_grad_(True)
    for p in model.parameters():
        if p.requires_grad:
            p.data = p.data.float()
    return model.to(device), tokenizer


def encode(tokenizer, examples, max_tokens):
    queries, cards = map(list, zip(*examples, strict=True))
    card_ids = tokenizer(cards, add_special_tokens=False, verbose=False)['input_ids']
    budget = max_tokens - tokenizer.num_special_tokens_to_add(pair=True) - 32
    if any(len(ids) > budget for ids in card_ids):
        raise ValueError(f'Candidate text exceeds its token budget ({budget}); keep all source conditions')
    return tokenizer(queries, cards, truncation='only_first', max_length=max_tokens, padding=False,
                     return_token_type_ids=False)['input_ids']


def pad(tokenizer, ids, device):
    return tokenizer.pad({'input_ids': ids}, padding=True, pad_to_multiple_of=8 if device.type == 'cuda' else None,
                         return_tensors='pt').to(device)


def trainable(model):
    return {name: p for name, p in model.named_parameters() if p.requires_grad}


def restore(model, saved):
    parameters = trainable(model)
    if parameters.keys() != saved.keys():
        raise ValueError('Checkpoint tensor names differ from model')
    with torch.no_grad():
        for name, p in parameters.items():
            p.copy_(saved[name])

