"""Run the sealed purchased-item validation panel with the shared coverage rubric."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


HERE = Path(__file__).resolve().parent
PANEL = HERE / "purchased-model-validation-panel.tsv"
PANEL_SHA256 = "31594cf6269b0ce5ae440aa9be46b07d33a00dad20fa94a2476f084300313a8e"


def main():
    spec = spec_from_file_location("purchased_model_validation_runner", HERE / "purchased-model-coverage.py")
    runner = module_from_spec(spec)
    spec.loader.exec_module(runner)
    runner.PANEL = PANEL
    runner.PANEL_SHA256 = PANEL_SHA256
    runner.main()


if __name__ == "__main__":
    main()
