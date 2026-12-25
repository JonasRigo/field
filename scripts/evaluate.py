"""Run only the public evaluation prompts. No user history is recorded."""

from contextlib import redirect_stdout
from io import StringIO
import json, time, resource, sys
from pathlib import Path
from field.config import connect, active, root
from field.controller import run
from field.zim_reader import Reader
from field import server

db = connect()
a = active(db, "zim")
cases = json.loads((root / "app/fixtures/evaluation.json").read_text())


def bench(threads):
    if server.running():
        raise RuntimeError("Stop field model first")

    def start():
        return server.start(threads=threads)

    try:
        for label in ("cold", "warm"):
            before = time.monotonic()
            t = run(db, next(iter(cases)), "ask", start=start)
            print(
                threads,
                label,
                t.phase,
                t.timings,
                round(time.monotonic() - before, 3),
                flush=True,
            )
    finally:
        server.stop()


if "--bench" in sys.argv:
    for n in (2, 4, 6):
        bench(n)
    sys.exit()

reader = Reader(root / a.path, a.digest)
for q, title in cases.items():
    out = StringIO()
    begin = time.monotonic()
    with redirect_stdout(out):
        turn = run(db, q, "ask" if "--answers" in sys.argv else "search", reader)
    if turn is None:
        print(
            json.dumps(
                dict(
                    question=q, expected=title, top5=[], phase="rejected", hit=not title
                )
            )
        )
        continue
    elapsed = time.monotonic() - begin
    titles = {}
    for query in turn.attempted:
        titles.update({e.id: e.title for e in reader.lookup(query)})
    found = [titles[i] for i in turn.ordered]
    print(
        json.dumps(
            dict(
                question=q,
                expected=title,
                top5=found,
                hit=title in found if title else not found,
                phase=turn.phase,
                elapsed=round(elapsed, 3),
                timings=turn.timings,
                peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                output=out.getvalue() if "--answers" in sys.argv else None,
            )
        ),
        flush=True,
    )
