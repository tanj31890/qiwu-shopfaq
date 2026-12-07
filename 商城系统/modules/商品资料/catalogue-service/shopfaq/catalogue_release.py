"""Load an installed set of reviewed catalogue files through the standard CLI."""

from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import re


ROLES = {
    "facts": "spec_catalog",
    "records": "spec_source_manifest",
    "contracts": "spec_field_contracts",
    "inventory": "spec_source_inventory",
}
REVIEWED = frozenset(ROLES)
LEGACY = frozenset(("facts", "records"))
PUBLIC_FEATURES = (
    "public_adjudication", "public_question_coverage", "public_typed_evidence", "public_source_claims",
    "public_question_frames", "public_pdf_specs", "public_mixed_authority", "public_source_relations",
)


def unique_keys(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("目录配置包含重复字段")
    return data


def profile_file(root, declaration):
    if not isinstance(declaration, dict) or declaration.keys() != {"path", "sha256"}:
        raise ValueError("目录配置需要文件路径和 SHA-256")
    text = declaration["path"]
    digest = declaration["sha256"]
    if (not isinstance(text, str) or not text or any(symbol in text for symbol in "\\:")
            or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)):
        raise ValueError("目录配置中的路径或 SHA-256 无效")
    relative = PurePosixPath(text)
    if relative.is_absolute() or not relative.parts or ".." in relative.parts:
        raise ValueError("目录配置只能引用安装目录内的文件")
    path = root.joinpath(*relative.parts).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError(f"目录配置缺少文件 {relative}")
    if sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"目录配置文件校验失败 {relative}")
    return path


def apply_catalogue_profile(args):
    if any(getattr(args, flag) for flag in ROLES.values()):
        raise ValueError("--catalogue-profile 与单独指定的目录文件不能同时使用")
    profile = args.catalogue_profile.resolve()
    data = json.loads(profile.read_bytes(), object_pairs_hook=unique_keys)
    if (not isinstance(data, dict) or data.keys() != {"schema", "catalogues"}
            or type(data["schema"]) is not int or data["schema"] != 1
            or not isinstance(data["catalogues"], list) or not data["catalogues"]):
        raise ValueError("未知目录配置格式")

    files = {flag: [] for flag in ROLES.values()}
    installed = set()
    for group in data["catalogues"]:
        if not isinstance(group, dict) or frozenset(group) not in {REVIEWED, LEGACY}:
            raise ValueError("每个目录需要事实和版本记录，审核合约与来源清单需成对提供")
        for role, declaration in group.items():
            path = profile_file(profile.parent, declaration)
            if path in installed:
                raise ValueError("目录配置重复引用同一文件")
            installed.add(path)
            files[ROLES[role]].append(path)
    if not files["spec_field_contracts"]:
        raise ValueError("安装配置缺少至少一组已审核目录")
    for name, paths in files.items():
        setattr(args, name, paths)
    for name in PUBLIC_FEATURES:
        setattr(args, name, True)
    args.commerce_api = True
