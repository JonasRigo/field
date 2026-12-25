import hashlib, shutil, tempfile
from .config import root
from .schemas import Manual
from .ranking import clean


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def stage(db, pdf, record):
    if record.stat().st_size > 1000000:
        raise ValueError("Manual metadata too large")
    m = Manual.model_validate_json(record.read_bytes())
    with pdf.open("rb") as f:
        signature = f.read(5)
    if (
        pdf.stat().st_size > 50000000
        or digest(pdf) != m.digest
        or signature != b"%PDF-"
    ):
        raise ValueError("invalid original PDF or checksum")
    target = root / "knowledge" / (m.digest + ".pdf")
    if not target.exists():
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
            with pdf.open("rb") as original:
                shutil.copyfileobj(original, tmp)
        from pathlib import Path

        staged = Path(tmp.name)
        if digest(staged) != m.digest:
            raise ValueError("PDF changed during import")
        staged.replace(target)
    if digest(target) != m.digest:
        raise ValueError("stored PDF mismatch")
    key = hashlib.sha256(m.model_dump_json().encode()).hexdigest()[:24]
    with db:
        db.execute(
            "INSERT OR IGNORE INTO manuals VALUES(?,?,0)", (key, m.model_dump_json())
        )
    return key


def show(db, key, review=False):
    row = db.execute(
        "SELECT record,reviewed FROM manuals WHERE id=?", (key,)
    ).fetchone()
    if not row or not (row[1] or review):
        return False
    m = Manual.model_validate_json(row[0])
    print(
        clean(
            f"{key} {m.organization} | {m.jurisdiction} | {m.revision} | {m.language}\n{m.url}\n{m.section}\n{m.text}"
        )
    )
    if review and not row[1]:
        print("Compare against", root / "knowledge" / (m.digest + ".pdf"))
        if digest(root / "knowledge" / (m.digest + ".pdf")) != m.digest:
            raise ValueError("PDF mismatch")
        if input("Type REVIEWED after checking the complete original: ") == "REVIEWED":
            with db:
                if not db.execute(
                    "UPDATE manuals SET reviewed=1 WHERE id=? AND reviewed=0", (key,)
                ).rowcount:
                    return True
                db.execute(
                    "INSERT INTO sections VALUES(?,?,?)", (key, m.section, m.text)
                )
    return True


def search(db, terms):
    if not db.execute("SELECT 1 FROM manuals WHERE reviewed=1").fetchone():
        print("Reviewed manuals unconfigured.")
        return
    terms = [
        t
        for t in terms
        if t not in {"emergency", "help", "urgent", "please", "aiuto", "hilfe"}
    ] or terms
    expr = " OR ".join('"' + w + '"' for w in terms)
    hits = db.execute(
        "SELECT id FROM sections WHERE sections MATCH ? ORDER BY rank LIMIT 3", (expr,)
    ).fetchall()
    if not hits:
        print("No matching reviewed section.")
    for (key,) in hits:
        show(db, key)
