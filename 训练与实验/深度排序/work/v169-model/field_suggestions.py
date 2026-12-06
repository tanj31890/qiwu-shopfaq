"""Rank field names in a buyer-selected comparison scope. Never fetch fact values."""

from hashlib import sha256
import json
import logging
import math
import os
from pathlib import Path
import re
from threading import Lock


HERE = Path(__file__).resolve().parent
MODEL = 'BAAI/bge-reranker-v2-m3'
SCOPE = 'shopfaq-v169-compare-field-order'
BASE_ENV = 'SHOPFAQ_FIELD_BGE_BASE'
MANIFEST_ENV = 'SHOPFAQ_FIELD_MANIFEST'
PIN_ENV = 'SHOPFAQ_FIELD_MANIFEST_SHA256'
NEUTRAL = re.compile(r'不(?:用|要|想).*推荐|别.*推荐|只列|自己选|退款|退货|订单|物流|售后|我收到|我这件')
AXES = ('测量部件', '参照边界', '测量方向和量', '测量状态')
# Catalogue definitions describe the quantity being requested, never a numerical specification.
ROLES = {
    '外宽': ('箱体', '左右最外侧', '水平方向左右的总宽度'),
    '外高': ('箱体', '底部到顶部', '竖直方向的总高度'),
    '外深': ('箱体', '前缘到后缘', '前后方向的总深度'),
    '包宽': ('包体', '左右最外侧', '水平方向左右的总宽度'),
    '包高': ('包体', '底部到顶部', '竖直方向的总高度'),
    '包深': ('包体', '前侧到背面', '前后方向的总厚度'),
    '整椅外宽': ('整把椅子', '左右最外侧含扶手', '整体左右总宽度'),
    '整椅外深': ('整把椅子', '前缘到后缘', '整体前后总深度'),
    '整椅外高': ('整把椅子', '地面到顶端', '竖直方向整体高度'),
    '座面前宽': ('椅子的座面', '座垫前沿左右两端', '坐垫前边的横向宽度'),
    '每套垫圈': ('装配用垫圈', '一套随附零件', '垫圈的数量'),
    '每盒袋数': ('外盒里的内袋', '一盒', '包含多少袋'),
    '每袋件数': ('内袋中的零件', '一袋', '包含多少个零件'),
    '每台用量': ('装配时所需的配件', '组装一台整机', '需要使用多少个零件'),
    '接口': ('连接处', '两件产品的接合部位', '连接规格或螺纹制式'),
    '最大厚度': ('夹具', '夹口上下两面', '能夹住台面的最厚尺寸'),
    '鞋垫内长': ('鞋内的鞋垫', '脚后跟到脚尖', '内部纵向长度'),
}
_lock = Lock()
_ranker = None
_failed = False


def digest(path):
    with Path(path).open('rb') as stream:
        return sha256_stream(stream)


def sha256_stream(stream):
    h = sha256()
    for block in iter(lambda: stream.read(4 * 1024 * 1024), b''):
        h.update(block)
    return h.hexdigest()


def source_pin():
    return digest(__file__)


def status():
    enabled = bool(os.environ.get(BASE_ENV)) and not _failed
    return {'enabled': enabled, 'model': MODEL if enabled else None}


def model_inputs(fields, condition, question):
    pattern = '|'.join(re.escape(name) for name in sorted(fields, key=lambda x: (-len(x), x)))
    masked = re.sub(pattern, '【规格】', question)
    focus = '选择顾客所指的规格字段。' + masked
    # Same single-turn role-row rendering as the fitting and evaluation code.
    query = '当前子问：' + focus[-160:]
    descriptions = []
    for name in fields:
        values = (*ROLES[name], condition)
        scope = '。'.join(f'{axis}：{value}' for axis, value in zip(AXES, values))
        descriptions.append(f'商品规格字段：{name}。含义：{values[1]}。{scope}')
    return query, descriptions


def attach_adapter(base_model, base_files, selected):
    import torch
    from peft import LoraConfig, get_peft_model, get_peft_model_state_dict, set_peft_model_state_dict

    state = torch.load(selected, map_location='cpu', weights_only=True)
    if state['config']['rank'] != 32 or state['config']['base'] != base_files:
        raise ValueError('Adapter base or rank differs')
    cfg = LoraConfig(r=32, lora_alpha=64, lora_dropout=.05,
                     target_modules=['query', 'value'], modules_to_save=['classifier'])
    model = get_peft_model(base_model, cfg)
    expected = get_peft_model_state_dict(model)
    actual = state['model']
    if set(actual) != set(expected):
        raise ValueError('Adapter tensor set differs')
    for key, tensor in actual.items():
        if tensor.shape != expected[key].shape or tensor.dtype != expected[key].dtype or not tensor.isfinite().all():
            raise ValueError('Invalid adapter tensor')
    if set_peft_model_state_dict(model, actual).unexpected_keys:
        raise ValueError('Unexpected adapter parameters')
    return model


def approved_adapter(base_files):
    manifest_path, pin = os.environ.get(MANIFEST_ENV), os.environ.get(PIN_ENV)
    if not manifest_path and not pin:
        return None
    if not manifest_path or not pin:
        raise ValueError('Incomplete adapter release configuration')
    path = Path(manifest_path)
    raw = path.read_bytes()
    if not re.fullmatch('[0-9a-f]{64}', pin) or sha256(raw).hexdigest() != pin:
        raise ValueError('Adapter release pin differs')
    release = json.loads(raw)
    if release['scope'] != SCOPE or release['base'] != base_files or release['runtime_sha256'] != source_pin():
        raise ValueError('Adapter runtime or release scope differs')
    selected = path.with_name('selected.pt')
    if digest(selected) != release['weights_sha256']:
        raise ValueError('Adapter weights differ from the approved artifact')
    return selected


def verify_base(path):
    pins = json.loads((HERE / 'bge.json').read_bytes())['files']
    if {p.name for p in path.iterdir() if p.is_file()} != set(pins):
        raise ValueError('Expected a directory with the six frozen base files')
    if any(digest(path / name) != pin for name, pin in pins.items()):
        raise ValueError('Base file digest differs')
    return pins


def offline_scorer(path, pins, selected=None):
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    tok = AutoTokenizer.from_pretrained(path, local_files_only=True, trust_remote_code=False)
    model = AutoModelForSequenceClassification.from_pretrained(path, local_files_only=True, trust_remote_code=False,
                                                               num_labels=1, use_safetensors=True)
    if selected:
        model = attach_adapter(model, pins, selected)
    model.cpu().eval()
    torch.set_num_threads(min(4, torch.get_num_threads()))

    @torch.inference_mode()
    def scores(fields, condition, question):
        query, choices = model_inputs(fields, condition, question)
        tokens = tok([query] * len(fields), choices, padding=True, max_length=256, pad_to_multiple_of=8,
                     truncation='longest_first', return_tensors='pt')
        result = model(**tokens).logits.float().flatten().tolist()
        if len(result) != len(fields) or not all(math.isfinite(v) for v in result):
            raise ValueError('Invalid model scores')
        return result
    return scores


def load_ranker():
    path = Path(os.environ[BASE_ENV])
    pins = verify_base(path)
    return offline_scorer(path, pins, approved_adapter(pins))


def suggest(catalogue, body):
    global _failed, _ranker
    if (not isinstance(body, dict) or set(body) != {'product', 'condition', 'question'}
            or any(not isinstance(v, str) or not 1 <= len(v.strip()) <= n or len(v) > n
                   for v, n in zip((body['product'], body['condition'], body['question']), (100, 100, 140)))):
        raise ValueError('请选定商品、工况，并填写不超过 140 字的字段描述。')
    condition, question = body['condition'], body['question'].strip()
    fields = sorted({field for row in catalogue if row['status'] == 'active' and row['product'] == body['product']
                     and row['condition'] == condition for field in row['fields']})
    if not fields:
        raise ValueError('所选商品与工况没有现行字段。')
    directory = dict(mode='directory', fields=fields)
    if (not status()['enabled'] or not 2 <= len(fields) <= 12 or not set(fields) <= ROLES.keys()
            or NEUTRAL.search(question)):
        return directory
    # An exact single field identifier is already a selection cue; masking it would erase the request.
    if question in fields:
        return directory
    with _lock:
        if _failed:
            return directory
        try:
            if _ranker is None:
                _ranker = load_ranker()
            scores = _ranker(fields, condition, question)
        except Exception as exc:
            _failed, _ranker = True, None
            logging.getLogger(__name__).warning('字段排序已回退到目录 (%s)', type(exc).__name__)
            return directory
    return {'mode': 'model', 'fields': [name for _, name in sorted(zip(scores, fields), key=lambda r: (-r[0], r[1]))]}
