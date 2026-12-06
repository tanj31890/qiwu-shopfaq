"""Use the frozen simulation scorer, changing only the host passed to the original runner."""
import importlib.util
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
path=HERE.parent/'v152-sim-e2e/run.py'
spec=importlib.util.spec_from_file_location('sim_e2e_runner',path)
runner=importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)
runner.HOST=Path(sys.argv[2]).resolve() if len(sys.argv)>2 else HERE
runner.replay(Path(sys.argv[1]))
