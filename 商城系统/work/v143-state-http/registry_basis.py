"""Load legacy public-field semantics from pinned members of the v129 release."""
from hashlib import sha256
from functools import lru_cache
import logging
from pathlib import Path
from types import MappingProxyType


REGISTRY = Path(__file__).resolve().parent / "registry"
INDICES = (
    ("registry-columns.json", "9035a181d56d5f17c8f73f318e228ef75ee145221ca29afeeb76d0aa1dd52c27", "INDEX", "_columns"),
    ("registry-manufacturer.json", "872dce4a1d871ccb532f23e95880095b295dc6a2c67c5d8351f57aac92db828a", "MANUFACTURER_INDEX", "_manufacturer_rows"),
)


class VerifiedBytes:
    def __init__(self, data):
        self.data = data

    def read_bytes(self):
        return self.data


@lru_cache(maxsize=1)
def _original_readers():
    import catalogue_basis as basis
    return {name: getattr(basis, name) for _, _, _, name in INDICES}


def install(directory=REGISTRY):
    import catalogue_basis as basis

    readers = _original_readers()
    result = {}
    for filename, expected, path_attr, reader_attr in INDICES:
        rows = {}
        try:
            source = (directory / filename).read_bytes()
            if sha256(source).hexdigest() != expected:
                raise ValueError("digest mismatch")
            # Use exactly the checked bytes as input to the original schema,
            # review-level and duplicate-key checks before serving requests.
            original_path = getattr(basis, path_attr)
            setattr(basis, path_attr, VerifiedBytes(source))
            try:
                reader = readers[reader_attr]
                reader.cache_clear()
                rows = reader()
            finally:
                setattr(basis, path_attr, original_path)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            logging.getLogger(__name__).warning("Public registry %s unavailable (%s)", filename, exc)
        mapping = MappingProxyType(rows)
        setattr(basis, reader_attr, lambda mapping=mapping: mapping)
        result[filename] = len(mapping)
    return result
