"""Build the local file layout used by the packaged models and their experiment inputs."""
import json
import os
from pathlib import Path
from shutil import copy2
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parent


def place(source, target):
    if target.is_file():
        if target.samefile(source):
            return
        if target.stat().st_size == source.stat().st_size and target.read_bytes() == source.read_bytes():
            return
    # Publish complete files even when two independent entry points start together.
    with NamedTemporaryFile(dir=target.parent, delete=False) as handle:
        temporary = Path(handle.name)
    try:
        temporary.unlink()
        try:
            os.link(source, temporary)
        except OSError:
            copy2(source, temporary)
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)


def prepare():
    layout = json.loads((ROOT / "tools" / "module-layout.json").read_bytes())
    aliases = layout["aliases"]

    def populate(source, target):
        target.mkdir(parents=True, exist_ok=True)
        for item in source.iterdir():
            if item.name in {"README.md", "__pycache__"} or item.suffix == ".pyc":
                continue
            name = aliases.get(item.relative_to(ROOT).as_posix(), item.name)
            destination = target / name
            if item.is_dir():
                populate(item, destination)
            else:
                place(item, destination)

    for name in layout["roots"]:
        base = ROOT / name
        for group in layout["groups"][name]:
            populate(base / "modules" / group, base / "work")
    for name, source in layout["files"].items():
        place(ROOT / source, ROOT / name)


if __name__ == "__main__":
    prepare()
