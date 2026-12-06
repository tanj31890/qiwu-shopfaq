"""Inspect adapter completeness without loading pretrained backbone weights."""


def expected_shapes(base, rank):
    import torch
    from peft import LoraConfig,get_peft_model,get_peft_model_state_dict
    from transformers import AutoConfig,AutoModelForSequenceClassification

    config = AutoConfig.from_pretrained(base,local_files_only=True,num_labels=1)
    with torch.device('meta'):
        model = AutoModelForSequenceClassification.from_config(config)
        adapter = get_peft_model(model,LoraConfig(r=rank,lora_alpha=rank*2,lora_dropout=.05,
                                                 target_modules=['query','value'],modules_to_save=['classifier']))
    return {key:tuple(value.shape) for key,value in get_peft_model_state_dict(adapter).items()}


def validate_state(state, expected):
    import torch

    fitted = state['model']
    if fitted.keys()!=expected.keys():
        raise ValueError('Checkpoint lacks a complete set of expected adapter tensors')
    for key,tensor in fitted.items():
        if (not isinstance(tensor,torch.Tensor) or tuple(tensor.shape)!=expected[key] or
                not tensor.is_floating_point() or not torch.isfinite(tensor).all()):
            raise ValueError(f'Invalid adapter tensor: {key}')


def validate_files(base, checkpoints, rank=32):
    import torch

    layout = expected_shapes(base,rank)
    for checkpoint in checkpoints:
        state = torch.load(checkpoint,map_location='cpu',weights_only=True)
        if state['config']['rank']!=rank:
            raise ValueError('Unexpected adapter rank')
        validate_state(state,layout)
