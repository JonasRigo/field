import re, time, signal, unicodedata
from . import manuals, server
from .config import active, root
from .ranking import clean, words, keywords, rank
from .schemas import Turn, Evidence
from .zim_reader import Reader

danger = re.compile(
    r"\b(emergency|urgent|help|sos|ambulance|collapsed|drowning|fainting|severe|attack|fracture|broken bone|shock|epipen|insulin|pill\w*|prescri\w*|paracetamol|ibuprofen|aspirin|antibiotic\w*|pregnan\w*|medical|health|wound\w*|fever|heart|asthma|poisoning|tornado|tsunami|explosion|gas leak|\d+\s*(?:mg|mcg|ml)|earthquake|fire|flood|danger|choking|bleed\w*|poison\w*|chest pain|stroke|unconscious|breath\w*|overdose|injur\w*|dose\w*|dosage|diagnos\w*|medicine|medication|drug|suicid\w*|heart attack|burns?|cpr|first aid|seizure|allerg\w*|treat\w*|symptom\w*|pain|mg|terremoto|aiuto|emergenza|incendio|dolore|erdbeben|hilfe|notfall|atemnot)\b",
    re.I,
)


def display(e, label=""):
    print(
        clean(
            f"{label} {e.title} | {e.heading} | {e.path} ¶{e.start} | {e.id}\n{e.text}"
        ),
        flush=True,
    )


def read(db, key):
    if manuals.show(db, key):
        return
    row = db.execute("SELECT record FROM locators WHERE id=?", (key,)).fetchone()
    if not row:
        raise ValueError("unknown source ID")
    e = Evidence.model_validate_json(row[0])
    metadata = db.execute("SELECT record FROM assets WHERE id=?", (e.asset,)).fetchone()
    if metadata:
        from .schemas import Asset

        a = Asset.model_validate_json(metadata[0])
        print(clean(f"{a.publisher} · {a.language} · {a.release}"))
    display(e)


def timeout(*_):
    raise TimeoutError("synthesis deadline")


def run(db, q, mode, reader=None, start=server.start, reply=None):
    begin = time.monotonic()
    q = unicodedata.normalize("NFKC", clean(q)).strip()
    if mode == "emergency" or danger.search(q):
        mode = "emergency"
        print(
            "Immediate danger in Italy or the EU? Call 112. Field cannot dispatch help.",
            flush=True,
        )
    if len(q) > 512 or not words(q) or set(words(q)) <= {"and", "or"}:
        print("Enter a nonempty question up to 512 characters.")
        return
    if db is None:
        # Announce urgent help before any persistent storage access.
        from .config import connect

        db = connect()
    terms = keywords(q) or words(q)
    turn = Turn(question=q, mode=mode, terms=terms)
    if mode == "emergency":
        manuals.search(db, terms)
        print("Encyclopedia background only")
    if reader is None:
        a = active(db, "zim")
        if not a:
            print("No active English archive.")
            return turn.model_copy(update=dict(failure="missing archive"))
        print(a.publisher, a.language, a.release)
        try:
            reader = Reader(root / a.path, a.digest)
        except Exception:
            print(
                "Archive missing or unreadable. Run field verify. Reviewed manuals remain independent."
            )
            return turn.model_copy(update=dict(failure="unreadable archive"))
    attempts = []
    hits = []
    retry = " ".join(terms)
    if '"' in q:
        retry = q
    elif (
        len(terms) > 1
        and not set(terms) & {"not", "no", "never", "without"}
        and not any(w[0].isdigit() for w in terms)
    ):
        retry = " ".join(terms) if len(words(q)) > len(terms) else terms[0]
    initial = q if len(terms) > 1 or '"' in q else terms[0]
    for query in dict.fromkeys([initial, retry]):
        if not query or len(query) > 512:
            continue
        attempts.append(query)
        candidates = reader.lookup(query)
        phrases = re.findall(r'"([^"]+)"', q)
        if phrases:
            candidates = [
                e
                for e in candidates
                if all(
                    " ".join(words(p)) in " ".join(words(e.title + " " + e.text))
                    for p in phrases
                )
            ]
        hits = rank(candidates, terms, q.casefold().startswith("why"))
        if hits:
            break
    turn = turn.model_copy(
        update=dict(phase="retrieved", attempted=attempts, ordered=[x.id for x in hits])
    )
    if not hits:
        print(
            "Insufficient evidence. Try narrower English keywords. Emergency reader: field emergency TOPIC"
        )
        return turn.model_copy(update=dict(failure="insufficient"))
    timings = {}
    for n, item in enumerate(hits[:3], 1):
        display(item, f"E{n}")
        if n == 1:
            timings["first"] = time.monotonic() - begin
    with db:
        db.executemany(
            "INSERT OR IGNORE INTO locators VALUES(?,?)",
            [(i.id, i.model_dump_json(exclude={"rank"})) for i in hits[:3]],
        )
    turn = turn.model_copy(update=dict(phase="displayed", timings=timings))
    if mode != "ask":
        return turn
    try:
        model = start()
        old = signal.signal(signal.SIGALRM, timeout)
        try:
            signal.alarm(300)
            answer, count = model.answer(q, hits[:3])
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, old)
        turn = turn.model_copy(update=dict(selected=[i.id for i in hits[:count]]))
        if answer.status == "answered":
            print("Local synthesis • check against excerpts")
            if reply is not None:
                reply.extend(
                    f"{c.text} [{', '.join(c.sources)}]" for c in answer.claims
                )
            for claim in answer.claims:
                print()
                print(claim.text, "[" + ", ".join(claim.sources) + "]")
        else:
            print("Insufficient evidence.")
        timings["final"] = time.monotonic() - begin
        return turn.model_copy(update=dict(phase=answer.status, timings=timings))
    except Exception as exc:
        reason = (
            clean(str(exc))
            if type(exc) in (RuntimeError, TimeoutError, ValueError)
            else type(exc).__name__
        )
        print("Sources only. Synthesis skipped.", reason[:130])
        return turn.model_copy(update=dict(failure=reason, phase="fallback"))
