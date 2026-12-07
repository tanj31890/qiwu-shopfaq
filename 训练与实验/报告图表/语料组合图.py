from __future__ import annotations

from collections import Counter, defaultdict
from hashlib import sha256
from math import cos, radians, sin
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.colors import to_rgb
from matplotlib.patches import Rectangle, Wedge
from matplotlib.legend_handler import HandlerTuple
from matplotlib.textpath import TextPath
import numpy as np


SOURCES = ('课程场景', 'ePQA', 'ESCI', 'semiPQA', 'xPQA', 'T2Ranking', 'hetPQA')
SPLITS = ('train', 'dev')
BUCKET_LIMITS = (2, 3, 4, 5, 8, 16, float('inf'))
BUCKET_LABELS = ('1–2', '3', '4', '5', '6–8', '9–16', '17+')
PANELS = {'优势测试': 'v169-advantage-panel', '未见商品测试': 'v169-unseen-panel'}
INK = '#24324B'
MUTED = '#4B5B74'
BLUE = '#1F3B73'
RED = '#E3AEBE'
PURPLE = '#D4C2D2'
TURN_COLORS = ('#B7CAE6', '#7599C8', '#376096')
MISSING_TURN_COLORS = ('#F2C8D3', '#DC98AF', '#B55F7E')
FONT = 'C:/Windows/Fonts/msyh.ttc'


def normalized_turns(turns):
    return tuple(''.join(turn.casefold().split()) for turn in turns)


def character_count(text):
    return sum(not char.isspace() for char in text)


def load_corpus(corpus):
    receipt = json.loads((corpus / 'receipt.json').read_bytes())
    groups = defaultdict(lambda: np.zeros((len(BUCKET_LABELS), 3, 2), dtype=int))
    lengths = defaultdict(list)
    source_counts = Counter()
    pairs = defaultdict(lambda: np.zeros(len(BUCKET_LABELS), dtype=int))
    fit_text = set()
    external = {name.lower(): name for name in SOURCES[1:]}
    for split in SPLITS:
        path = corpus / f'{split}.jsonl'
        checksum = sha256()
        count = 0
        with path.open('rb') as records:
            for raw in records:
                checksum.update(raw)
                record = json.loads(raw)
                scenario = record['scenario']
                source = (external[scenario.split('_')[1]]
                          if scenario.startswith('external_') else SOURCES[0])
                candidates = len(record['ids'])
                turns = record['turns']
                if not candidates or not turns:
                    raise ValueError(f'{path.name} 含无效排序样本')
                fit_text.add(normalized_turns(turns))
                bucket = next(i for i, limit in enumerate(BUCKET_LIMITS) if candidates <= limit)
                groups[(source, split)][bucket, min(len(turns), 3) - 1, int(not record['gold'])] += 1
                source_counts[source] += 1
                pairs[(source, split)][bucket] += candidates
                if len(turns) > 1:
                    focus_length = character_count(record['focus'])
                    full_length = sum(map(character_count, turns))
                    lengths[split].append((focus_length, full_length))
                count += 1
        if checksum.hexdigest() != receipt['files'][path.name] or count != receipt['rows'][split]:
            raise ValueError(f'{path.name} 与语料凭据不一致')

    evaluations = {}
    seen_eval = set()
    for name, folder in PANELS.items():
        public_file = f'{folder}/public.json'
        public = (corpus.parents[1] / public_file).read_bytes()
        if sha256(public).hexdigest() != receipt['checked_public_panels'][public_file]:
            raise ValueError(f'{public_file} 与公开评测凭据不一致')
        cases = json.loads(public)
        labels = json.loads((corpus.parents[1] / folder / 'labels.json').read_bytes())
        texts = {normalized_turns(case['turns']) for case in cases}
        if texts & (fit_text | seen_eval):
            raise ValueError(f'{folder} 含跨集重复完整对话')
        seen_eval.update(texts)
        if len(cases) != len(labels) or {case['id'] for case in cases} != labels.keys():
            raise ValueError(f'{folder} 的标签与题目不匹配')
        sizes = Counter()
        no_target = empty = 0
        for case in cases:
            label = labels[case['id']]
            target = label['target_field']
            matching = label['evidence_by_field'][target] if target else []
            if not set(matching) <= case['menu'].keys():
                raise ValueError(f'{case["id"]} 的目标证据超出候选菜单')
            sizes[len(case['menu'])] += 1
            empty += bool(target and not matching)
            no_target += not target
        evaluations[name] = (len(cases), len(texts), empty, no_target, sizes)
    return groups, source_counts, pairs, lengths, evaluations


def title(fig, x, y, letter, heading, display):
    fig.text(x, y, f'{letter}   {heading}', fontsize=8.1, color=INK, fontproperties=display)


def draw_rings(fig, groups):
    ring_labels = []
    for x, source in zip((.023, .248), SOURCES[:2]):
        ax = fig.add_axes((x, .626, .211, .284), aspect='equal')
        ax.set(xlim=(-1.24, 1.24), ylim=(-1.22,1.22))
        ax.axis('off')
        for i, label in enumerate(BUCKET_LABELS):
            angle = 90 - i*360/len(BUCKET_LABELS)
            lo, hi = (angle-25, angle+25)
            dx, dy = cos(radians(angle)), sin(radians(angle))
            for split, inner, outer, fill, label_radius in (
                ('train', .18, .65, '#5C7FB8', .42),
                ('dev', .675, 1.08, '#E9A3B9', .8775),
            ):
                joint = groups[(source, split)]
                rate = joint[i].sum() / joint.sum()
                strength = np.clip(rate/.60, 0, 1)
                shade = 1 - (1 - np.array(to_rgb(fill))) * strength
                ax.add_patch(Wedge((0,0), outer, lo, hi, width=outer-inner,
                                   fc=shade, ec='#DCE4EF', lw=.32))
                reading = ax.text(label_radius*dx, label_radius*dy, f'{rate*100:.1f}' if rate else '0',
                                  color='#202D41', ha='center', va='center', fontsize=4.8)
                ring_labels.append((ax, reading, inner, outer, lo, hi, dx, dy, label_radius))
            ax.text(1.175*dx, 1.175*dy, label, ha='left' if dx > .65 else 'right' if dx < -.65 else 'center', va='center', fontsize=5.95, color=INK)
        ax.text(0,0,'%',ha='center',va='center',fontsize=5.6,color=MUTED)
        fig.text(x+.104,.615,source,ha='center',fontsize=6.25,color=INK)
    fig.text(.461,.946,'内蓝训练　外粉开发　色深对应占比 0–60%',
             ha='right',fontsize=5.6,color=MUTED)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    margin = renderer.points_to_pixels(.60)
    for ax, reading, inner, outer, lo, hi, dx, dy, preferred in ring_labels:
        lower = np.array([cos(radians(lo)), sin(radians(lo))])
        upper = np.array([cos(radians(hi)), sin(radians(hi))])
        to_data = ax.transData.inverted()
        radii = np.linspace(inner, outer, 151)
        for radius in sorted(radii, key=lambda value: abs(value - preferred)):
            reading.set_position((radius*dx, radius*dy))
            bounds = reading.get_window_extent(renderer).padded(margin)
            corners = to_data.transform(bounds.corners())
            # The closest point of the text box must also clear the inner arc.
            nearest = np.maximum(corners.min(axis=0), 0) + np.minimum(corners.max(axis=0), 0)
            if (np.linalg.norm(nearest) >= inner
                    and np.all(np.linalg.norm(corners, axis=1) <= outer)
                    and np.all(lower[0]*corners[:, 1] - lower[1]*corners[:, 0] >= 0)
                    and np.all(corners[:, 0]*upper[1] - corners[:, 1]*upper[0] >= 0)):
                break
        else:
            raise ValueError(f'双环读数超出扇区：{reading.get_text()}')


def tree_regions(weights, x=0, y=0, w=1, h=1):
    if len(weights) == 1:
        return [(weights[0][0], x, y, w, h)]
    total = sum(weight for _, weight in weights)
    cut = min(range(1, len(weights)), key=lambda i: abs(sum(weight for _, weight in weights[:i])-total/2))
    partition = sum(weight for _, weight in weights[:cut])/total
    if w >= h:
        side = w*partition
        return tree_regions(weights[:cut],x,y,side,h)+tree_regions(weights[cut:],x+side,y,w-side,h)
    side = h*partition
    return tree_regions(weights[:cut],x,y+h-side,w,side)+tree_regions(weights[cut:],x,y,w,h-side)


def draw_trees(fig, counts, groups, pairs):
    ordered = sorted(counts, key=counts.get, reverse=True)
    pair_counts = {source: sum(pairs[(source, split)].sum() for split in SPLITS) for source in SOURCES}
    palette = dict(zip(ordered, ('#1F3B73','#8AA6CE','#B3C4E0','#D4C2D2','#E3AEBE','#EFA5B4','#5C7FB8')))
    for x, weights, split_data in ((.485, counts, groups), (.742, pair_counts, pairs)):
        ax = fig.add_axes((x,.670,.234,.243))
        ax.axis('off')
        total = sum(weights.values())
        shelf = sum(weights[name] for name in ordered[4:])/total
        regions = tree_regions([(name, weights[name]) for name in ordered[:4]], y=shelf, h=1-shelf)
        left = 0
        for name in ordered[4:]:
            width = weights[name]/total/shelf
            regions.append((name,left,0,width,shelf))
            left += width
        for name,x0,y,w,h in regions:
            ax.add_patch(Rectangle((x0,y),w,h,fc=palette[name],ec='white',lw=.6))
            color = 'white' if name == ordered[0] else INK
            share = weights[name]/total
            assert np.isclose(w*h,share)
            label = f'{name} {share:.1%}' if name in ordered[4:] or h < .15 else f'{name}\n{share:.1%}'
            size = 6.25
            if name in ordered[4:]:
                prop = font_manager.FontProperties(fname=FONT)
                extent = TextPath((0,0), label, size=1, prop=prop).get_extents()
                size = min(5.1, (w*.234*fig.get_figwidth()*72-2)/extent.width)
            ax.text(x0+w/2,y+h/2,label,ha='center',va='center',fontsize=size,color=color)
        fig.text(x+.117,.641,f'{total:,}',ha='center',fontsize=6.6,color=INK)
        train, dev = (sum(split_data[(name, split)].sum() for name in SOURCES)
                      for split in SPLITS)
        assert train + dev == total
        fig.text(x+.117,.612,f'训练 {train:,}　开发 {dev:,}',
                 ha='center',fontsize=5.8,color=MUTED)


def draw_distribution(fig, groups, pairs, lengths):
    facets = [(SOURCES[0], 'train'), (SOURCES[0], 'dev'), ('ESCI', 'train'),
              ('ePQA', 'train'), ('ePQA', 'dev'), ('semiPQA', 'train'),
              ('xPQA', 'train'), ('T2Ranking', 'train'), ('hetPQA', 'train')]
    for index, (source, split) in enumerate(facets):
        row, col = divmod(index, 3)
        ax = fig.add_axes((.065 + .318 * col, .414 - row*.157, .254, .087))
        joint = groups[(source, split)]
        total = joint.sum()
        shares = joint / total
        base = np.zeros(len(BUCKET_LABELS))
        xs = np.arange(len(BUCKET_LABELS))
        for turn, (matched_color, missing_color) in enumerate(zip(TURN_COLORS, MISSING_TURN_COLORS)):
            matched, missing = shares[:, turn, :].T
            ax.bar(xs, matched, bottom=base, color=matched_color, width=.82, zorder=2)
            ax.bar(xs, missing, bottom=base+matched, color=missing_color, width=.82, zorder=2)
            base += matched + missing
        pair_mass = pairs[(source, split)] / pairs[(source, split)].sum()
        ax.stairs(pair_mass, np.arange(len(xs)+1)-.5, baseline=None, color='#3A5A96', lw=.68, zorder=3)
        for x, mass in enumerate(pair_mass):
            ax.add_patch(Rectangle((x-.41, 1.05), .82, .28, fc='#EDF2FA', ec='none'))
            reading = '0' if not mass else '<0.1' if mass < .001 else f'{100*mass:.1f}'
            ax.text(x, 1.19, reading, fontsize=4.85, ha='center', va='center', color=BLUE)
        ax.set(xlim=(-.58, len(xs)-.42), ylim=(0,1.33))
        ax.set_yticks([.5, 1], ['50%', '100%'] if col == 0 else ['', ''])
        ax.set_xticks(xs, BUCKET_LABELS)
        missing = joint[:,:,1].sum()/total
        missing_text = '<0.1%' if 0 < missing < .001 else f'{missing:.1%}'
        ax.text(1, 1.12, f'缺证 {missing_text}', transform=ax.transAxes,
                ha='right', fontsize=5.2, color=MUTED)
        ax.tick_params(length=0, pad=1.5, labelsize=5.6)
        ax.spines[['left','right','top']].set_visible(False)
        ax.spines['bottom'].set(color='#B3C1CE', linewidth=.45)
        ax.grid(axis='y', color='#E3E7ED', lw=.45)
        split_name = '训练' if split == 'train' else '开发'
        ax.text(0, 1.12, f'{source}　{split_name}  {total:,} 组',
                transform=ax.transAxes, fontsize=6.3, color=BLUE if split == 'train' else INK)
    swatches = [tuple(Rectangle((0, 0), 1, 1, fc=color) for color in colors)
                for colors in zip(TURN_COLORS, MISSING_TURN_COLORS)]
    fig.legend(swatches, ['1 轮', '2 轮', '3+ 轮　蓝有证 / 粉缺证'],
               handler_map={tuple: HandlerTuple(ndivide=None, pad=0)},
               loc='center right', bbox_to_anchor=(.96, .546), ncol=3, frameon=False,
               fontsize=6.1, columnspacing=.95, handletextpad=.35, handlelength=1.65)
    fig.text(.5, .052, '每组的候选证据条数', ha='center', fontsize=6.45, color=INK)
    summaries = []
    for split, name in zip(SPLITS, ('训练', '开发')):
        data = lengths[split]
        focus, dialogue = np.median(data, axis=0)
        summaries.append(f'{name} {len(data):,} 组，{focus:g} → {dialogue:g} 字')
    fig.text(.96, .568, '多轮中位字数（焦点 → 全文）　' + '　｜　'.join(summaries),
             ha='right', va='baseline', fontsize=6.0, color=MUTED)


def draw_corpus(output, corpus=None):
    if corpus is None:
        corpus = (output.parents[1] / '训练与实验/深度排序/work'
                  / 'v169-recovery/conversation-fit')
    groups, counts, pairs, lengths, evaluations = load_corpus(corpus)
    evidence = {
        'multi_turn': {split: {'groups': len(data), 'median_focus_and_full_chars':
                               np.median(data, axis=0).tolist()}
                       for split, data in lengths.items()},
        'independent_evaluation': {
            PANELS[name]: {'cases': cases, 'unique_normalized_dialogues': unique,
                           'target_supported': cases-missing-no_target, 'target_missing': missing,
                           'no_target': no_target, 'candidate_counts': sizes}
            for name, (cases, unique, missing, no_target, sizes) in evaluations.items()
        },
    }
    (output / '排序语料补充核验.json').write_text(
        json.dumps(evidence, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    font_manager.fontManager.addfont(FONT)
    font_name = font_manager.FontProperties(fname=FONT).get_name()
    display = font_manager.FontProperties(fname='C:/Windows/Fonts/msyhbd.ttc')
    with plt.rc_context({'font.family': font_name, 'pdf.fonttype': 42}):
        fig = plt.figure(figsize=(7.12, 4.08), dpi=400)
        title(fig, .027, .945, 'a', '候选规模', display)
        title(fig, .485, .945, 'b', '样本组数', display)
        title(fig, .742, .945, 'c', '候选配对数', display)
        draw_rings(fig, groups)
        draw_trees(fig, counts, groups, pairs)
        title(fig, .027, .566, 'd', '候选规模与对话轮数', display)
        fig.text(.03,.538,'柱高为样本组占比，阶梯线与格顶数字为候选配对量占比（%）',fontsize=5.9,color=BLUE)
        draw_distribution(fig, groups, pairs, lengths)
        for suffix in ('pdf', 'png'):
            fig.savefig(output / f'04-排序语料结构.{suffix}', dpi=400, facecolor='white')
        plt.close(fig)


if __name__ == '__main__':
    draw_corpus(Path(__file__).resolve().parent)
