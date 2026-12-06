"""Reuse the pinned throughput/memory probe with the v169 model input path."""

import argparse
import importlib.util
from pathlib import Path


HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('inherited_profile',HERE.parent/'v166-training/profile_gpu.py')
profile=importlib.util.module_from_spec(spec)
spec.loader.exec_module(profile)
profile.HERE=HERE


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ('base','data','out','init'):
        p.add_argument('--'+arg,type=Path,required=True)
    p.add_argument('--pin',required=True)
    p.add_argument('--budget',type=int,required=True)
    profile.run(p.parse_args())
