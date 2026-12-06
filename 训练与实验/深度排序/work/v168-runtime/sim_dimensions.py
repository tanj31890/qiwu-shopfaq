"""Add version-specific outer dimensions to existing simulated retail sheets."""

from functools import lru_cache
import importlib.util
from pathlib import Path


WORK = Path(__file__).resolve().parents[1]
CORE_FIELDS = dict(width='外宽', height='外高', depth='外深')
BAG_FIELDS = dict(width='包宽', height='包高', depth='包深')
CHAIR_FIELDS = dict(width='整椅外宽', height='整椅外高', depth='整椅外深')
EXTERNAL = {
    'SIM-TOTE-1': (CORE_FIELDS, {'外深': (295, 'mm')}),
    'SIM-TOTE-2': (CORE_FIELDS, {'外深': ('29.5', 'cm')}),
    'SIM-TOTE-3': (CORE_FIELDS, {'外深': (295, 'mm')}),
    'SIM-TOTE-4': (CORE_FIELDS, {'外深': (270, 'mm')}),
    'SIM-BAG-1': (BAG_FIELDS, {'包深': (190, 'mm')}),
    'SIM-BAG-2': (BAG_FIELDS, {}),
    'SIM-CHAIR-1': (CHAIR_FIELDS, {'整椅外宽': (655, 'mm'), '整椅外高': (1040, 'mm'), '整椅外深': ('67.5', 'cm')}),
    'SIM-CHAIR-2': (CHAIR_FIELDS, {'整椅外宽': (650, 'mm'), '整椅外高': (1030, 'mm'), '整椅外深': (670, 'mm')}),
}


@lru_cache(maxsize=1)
def catalogue():
    spec = importlib.util.spec_from_file_location('catalogue_v167', WORK/'v167-runtime/catalogue.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    rows = []
    for doc in module.CATALOGUE:
        if doc['id'] not in EXTERNAL:
            rows.append(doc)
            continue
        mapping, values = EXTERNAL[doc['id']]
        fields = dict(doc['fields'], **{name: dict(value=value, unit=unit) for name, (value, unit) in values.items()})
        rows.append(dict(doc, fields=fields, dimensions={axis: name for axis, name in mapping.items() if name in fields}))
    return tuple(rows)
