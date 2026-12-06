"""Online snapshots of the three local commerce databases; restore into a fresh directory."""

import argparse
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import time


LOCAL = Path(__file__).resolve().parent / "local-run"
TABLES = {
    "support.sqlite3": {"tickets"},
    "commerce.sqlite3": {"as_claims", "as_events", "as_ledger"},
    "commerce-access.sqlite3": {"commerce_customer_sessions"},
}
ALL_ROLE_TABLES = set.union(*TABLES.values())


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def readonly(path, *, immutable=False):
    uri = path.resolve(strict=True).as_uri() + "?mode=ro"
    return sqlite3.connect(uri + ("&immutable=1" if immutable else ""), uri=True, timeout=5)


def check_db(conn, name):
    conn.execute("PRAGMA trusted_schema=OFF")
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if tables.intersection(ALL_ROLE_TABLES) != TABLES[name]:
        raise ValueError(f"Database role/schema mismatch for {name}")
    if conn.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError(f"SQLite integrity check failed for {name}")
    if conn.execute("PRAGMA foreign_key_check").fetchone() is not None:
        raise ValueError(f"Foreign key check failed for {name}")


def publish(staged, destination):
    # Atomic visibility, and no replacement of even an empty directory created by another writer.
    if os.name == "nt":
        os.rename(staged, destination)
    elif sys.platform.startswith("linux"):
        import ctypes
        libc = ctypes.CDLL(None, use_errno=True)
        rename = getattr(libc, "renameat2", None)
        if rename is None:
            raise OSError("Atomic no-replace directory publication requires renameat2 on Linux")
        if rename(-100, os.fsencode(staged), -100, os.fsencode(destination), 1) != 0:
            code = ctypes.get_errno()
            raise OSError(code, os.strerror(code), str(destination))
    else:
        raise OSError("Atomic publication is supported on Windows and Linux")


def fresh_directory(path):
    dest = path.absolute()
    if os.path.lexists(dest):
        raise FileExistsError(f"Destination already exists: {dest}")
    if not dest.parent.is_dir():
        raise ValueError(f"Destination parent must exist: {dest.parent}")
    return dest


def snapshot(sources, destination):
    paths = {name: Path(sources[name]).resolve(strict=True) for name in TABLES}
    identities = {(p.stat().st_dev, p.stat().st_ino) for p in paths.values()}
    if any(not p.is_file() for p in paths.values()) or len(identities) != len(TABLES):
        raise ValueError("Specify three distinct existing database files")
    dest = fresh_directory(destination)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".shopfaq-backup-") as temporary:
        stage = Path(temporary) / "bundle"
        stage.mkdir(mode=0o700)
        metadata = {"format": 1, "started_at": now(), "consistency": "per_database", "files": {}}
        for name,path in paths.items():
            out = stage / name
            with closing(readonly(path)) as source, closing(sqlite3.connect(out)) as target:
                last_success = time.monotonic()

                def progress(status, remaining, total):
                    nonlocal last_success
                    if status in (5, 6):  # SQLITE_BUSY, SQLITE_LOCKED (also works on Python 3.10)
                        if time.monotonic() - last_success > 5:
                            raise TimeoutError(f"Database remained busy: {name}")
                    else:
                        last_success = time.monotonic()

                source.backup(target, pages=128, sleep=0.05, progress=progress)
                target.execute("PRAGMA journal_mode=DELETE")
                check_db(target, name)
            metadata["files"][name] = {"bytes": out.stat().st_size, "sha256": sha256(out), "captured_at": now()}
        (stage/"manifest.json").write_text(json.dumps(metadata, indent=2)+"\n", encoding="utf-8")
        verify(stage)
        publish(stage, dest)
    return dest


def manifest(bundle):
    if bundle.is_symlink() or not bundle.is_dir():
        raise ValueError("Backup must be an existing directory")
    expected = set(TABLES) | {"manifest.json"}
    if {p.name for p in bundle.iterdir()} != expected:
        raise ValueError("Unexpected or missing files in the backup directory")
    for name in expected:
        p = bundle / name
        if p.is_symlink() or not p.is_file():
            raise ValueError(f"Missing regular backup file: {name}")
    data = json.loads((bundle/"manifest.json").read_text(encoding="utf-8"))
    if (not isinstance(data, dict) or data.get("format") != 1 or data.get("consistency") != "per_database"
            or not isinstance(data.get("files"), dict) or set(data["files"]) != set(TABLES)):
        raise ValueError("Invalid backup manifest")
    return data


def check_copy(path, name, entry):
    if (not isinstance(entry, dict) or type(entry.get("bytes")) is not int or
            entry["bytes"] != path.stat().st_size or entry.get("sha256") != sha256(path)):
        raise ValueError(f"Backup digest or size mismatch for {name}")
    with closing(readonly(path, immutable=True)) as conn:
        check_db(conn, name)


def verify_review_links(bundle):
    from manual_reviews import check_backup_links
    with closing(readonly(bundle/"commerce.sqlite3", immutable=True)) as commerce:
        with closing(readonly(bundle/"support.sqlite3", immutable=True)) as tickets:
            check_backup_links(commerce,tickets)


def verify(bundle):
    data = manifest(bundle)
    for name in TABLES:
        check_copy(bundle/name, name, data["files"][name])
    verify_review_links(bundle)
    return bundle


def revoke_restored_sessions(path):
    # The authentication store removes expired sessions when issuing a token. Keep
    # restoration history in a separate table so issuance cannot erase the audit.
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("DROP TABLE IF EXISTS commerce_customer_invites")
        conn.execute("""CREATE TABLE IF NOT EXISTS commerce_restore_revocations (
            session_id TEXT PRIMARY KEY NOT NULL,
            customer_id TEXT NOT NULL,
            original_expires_at INTEGER NOT NULL,
            revoked_at TEXT NOT NULL
        )""")
        conn.execute("""INSERT INTO commerce_restore_revocations
               (session_id, customer_id, original_expires_at, revoked_at)
               SELECT session_id, customer_id, expires_at, ? FROM commerce_customer_sessions""", (now(),))
        conn.execute("DELETE FROM commerce_customer_sessions")
        if conn.execute("SELECT 1 FROM commerce_customer_sessions LIMIT 1").fetchone() is not None:
            raise ValueError("Restored sessions remain active")
        check_db(conn, "commerce-access.sqlite3")


def restore(bundle, destination):
    data = manifest(bundle)
    dest = fresh_directory(destination)
    if bundle.resolve() in dest.resolve().parents:
        raise ValueError("Choose a restore destination outside the backup")
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".shopfaq-restore-") as temporary:
        stage = Path(temporary) / "databases"
        stage.mkdir(mode=0o700)
        for name in TABLES:
            out = stage / name
            shutil.copyfile(bundle/name, out)
            check_copy(out, name, data["files"][name])
        verify_review_links(stage)
        revoke_restored_sessions(stage/"commerce-access.sqlite3")
        publish(stage, dest)
    return dest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    backup = commands.add_parser("backup", help="Snapshot committed data into a new directory")
    backup.add_argument("--support-db", type=Path, default=LOCAL/"support.sqlite3")
    backup.add_argument("--commerce-db", type=Path, default=LOCAL/"commerce.sqlite3")
    backup.add_argument("--commerce-access-db", type=Path, default=LOCAL/"commerce-access.sqlite3")
    backup.add_argument("--out", type=Path, required=True)
    check = commands.add_parser("verify", help="Check the three snapshots against the manifest")
    check.add_argument("--backup", type=Path, required=True)
    recover = commands.add_parser("restore", help="Restore all three databases into a new directory")
    recover.add_argument("--backup", type=Path, required=True)
    recover.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "backup":
            sources = {"support.sqlite3": args.support_db, "commerce.sqlite3": args.commerce_db,
                       "commerce-access.sqlite3": args.commerce_access_db}
            result = snapshot(sources, args.out)
        elif args.command == "verify":
            result = verify(args.backup)
        else:
            result = restore(args.backup, args.out)
        report = {"operation": args.command, "directory": str(result.absolute()), "databases": len(TABLES)}
        if args.command == "restore":
            report["previous_sessions_revoked"] = True
        print(json.dumps(report))
    except (OSError, ValueError, sqlite3.Error) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
