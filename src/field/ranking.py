import math, re, unicodedata
from collections import Counter
from hashlib import sha256
from .schemas import Evidence


def clean(s):
    s = re.sub(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\].*?(?:\x07|\x1b\\))", "", s, flags=re.S)
    return "".join(c for c in s if c in "\n\t" or unicodedata.category(c)[0] != "C")


def words(s):
    return re.findall(
        r"[^\W_]+(?:[.,'][^\W_]+)*", unicodedata.normalize("NFKC", s).casefold()
    )


generic = set(
    "what when where who why how does do did can would should is it are was were a an the of about to in for explain tell me please point".split()
)


def keywords(s):
    return [
        w
        for p in re.findall(r'"[^"]+"|[^\s"]+', s)
        for w in words(p)
        if p.startswith('"') or w not in generic
    ]


def evidence(asset, path, title, heading, n, body):
    key = sha256(f"{asset}\0{path}\0{n}:{n}".encode()).hexdigest()[:24]
    return Evidence(
        id=key,
        asset=asset,
        path=path,
        title=title,
        heading=heading,
        start=n,
        end=n,
        text=body,
    )


def rank(items, terms, why=False):
    if not items or not terms:
        return []
    docs = [Counter(words(i.text)) for i in items]
    avg = max(1, sum(map(lambda d: sum(d.values()), docs)) / len(items))
    freq = Counter(w for d in docs for w in d)
    query = set(terms)
    scored = []
    for i, d in zip(items, docs):
        head = query.intersection(words(i.title + " " + i.heading))
        matched = query.intersection(d)
        if not matched or len(head | matched) < max(1, math.ceil(len(query) * 0.6)):
            continue
        k = 1.2 * (0.25 + 0.75 * sum(d.values()) / avg)
        score = sum(
            math.log((len(items) + 1) / (freq[w] + 0.5)) * 2.2 * d[w] / (d[w] + k)
            for w in matched
        )
        title = words(i.title)
        direct = title == terms or title == terms[:1]
        lead = 4 / max(i.start, 1) if len(i.text) > 60 else 0
        score += len(matched) * 1.5 + len(head) * 0.45 + direct * (3 + lead)
        if why and re.search(r"(?i)\b(this is why|because|due to)\b", i.text):
            score += 2
        if "this is why" in i.text.casefold() and why:
            score += 1
        if len(i.text) > 1800:
            score *= 0.15
        scored.append((score, len(head), len(matched), i))
    out = []
    seen = []
    for score, _, _, i in sorted(scored, key=lambda x: x[:3], reverse=True):
        tokens = set(words(i.text))
        if any(len(tokens & s) > 0.82 * min(len(tokens), len(s)) for s in seen):
            continue
        seen.append(tokens)
        out.append(i.model_copy(update={"rank": score}))
        if len(out) == 5:
            break
    return out
