import json, shutil, subprocess
from . import server
from .schemas import Asset
from .config import root, active
from .manuals import digest
from .zim_reader import Reader


def probe(kind, path, a):
    if digest(path) != a.digest:
        raise ValueError("SHA-256 mismatch for " + path.name)
    if kind == "zim":
        reader = Reader(path, a.digest)
        if not reader.archive.has_fulltext_index or not reader.lookup("compass"):
            raise RuntimeError("archive probe failed")
    elif kind == "model":
        if server.running():
            raise RuntimeError("stop model before activation")
        c = server.start(path, explicit=True)
        try:
            c.count(
                c.post(
                    "/apply-template",
                    dict(messages=[dict(role="user", content="Ready?")]),
                )["prompt"]
            )
        finally:
            server.stop()


def fetch(db, kind):
    data = json.loads((root / "app/assets.json").read_text())[kind]
    size = data.pop("size")
    a = Asset(**data, verified=False)
    final = root / a.path
    final.parent.mkdir(exist_ok=True)
    part = final.with_suffix(final.suffix + ".part")
    if final.exists():
        probe(kind, final, a)
    else:
        have = part.stat().st_size if part.exists() else 0
        if shutil.disk_usage(final.parent).free < size - have + 500000000:
            raise RuntimeError("low disk space")
        if have < size:
            subprocess.run(
                [
                    "curl",
                    "-fSL",
                    "--proto",
                    "=https",
                    "--retry",
                    "3",
                    "--speed-time",
                    "60",
                    "--speed-limit",
                    "10000",
                    "-C",
                    "-",
                    "-o",
                    str(part),
                    a.url,
                ],
                check=True,
            )
        probe(kind, part, a)
        part.rename(final)
    with db:
        db.execute("UPDATE assets SET active=0 WHERE kind=?", (kind,))
        db.execute(
            "INSERT OR REPLACE INTO assets VALUES(?,?,?,1)",
            (a.digest, kind, a.model_copy(update={"verified": True}).model_dump_json()),
        )
    print("Activated", a.path)


def verify(db):
    failures = []
    for kind in ["zim", "model"]:
        a = active(db, kind)
        ok = a and (root / a.path).is_file() and digest(root / a.path) == a.digest
        print(kind, "verified" if ok else "missing or damaged")
        if not ok:
            failures.append(kind)
    for (row,) in db.execute("SELECT record FROM manuals"):
        from .schemas import Manual

        m = Manual.model_validate_json(row)
        if digest(root / "knowledge" / (m.digest + ".pdf")) != m.digest:
            failures.append(m.section)
    if failures or db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        raise RuntimeError("integrity checks incomplete")
