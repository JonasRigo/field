"""Recheck the public evaluation output locally without a second model pass."""

import json, re, sys
from types import SimpleNamespace
from field.validation import validate, check_support

for line in sys.stdin:
    row = json.loads(line)
    output = row.pop("output", "")
    if row["phase"] == "answered":
        excerpts, claims = output.split("Local synthesis • check against excerpts\n")
        items = [
            SimpleNamespace(text=t.strip())
            for t in re.split(r"^E\d+ [^\n]*\n", excerpts, flags=re.M)[1:4]
        ]
        parsed = []
        for claim in filter(str.strip, claims.splitlines()):
            text, refs = claim.rsplit(" [", 1)
            parsed.append(dict(text=text, sources=refs[:-1].split(", ")))
        try:
            answer = validate(
                json.dumps(dict(status="answered", claims=parsed)), len(items)
            )
            check_support(answer, items)
            row["check"] = "passed"
        except ValueError as exc:
            row["check"] = "rejected: " + str(exc).splitlines()[0]
    print(json.dumps(row))
