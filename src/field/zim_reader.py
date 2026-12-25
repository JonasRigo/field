from bs4 import BeautifulSoup
from libzim.reader import Archive
from libzim.search import Query, Searcher
from .ranking import clean, words, evidence, keywords
import re, sys


def warn(message):
    print(clean(message), file=sys.stderr)


def extract(html, asset, path, title):
    soup = BeautifulSoup(html, "html.parser")
    for el in soup.select(
        "nav,script,style,footer,aside,sup.reference,sup[id^=cite_ref],.references,.navbox,.reflist,.mw-editsection,[role=navigation]"
    ):
        el.decompose()
    for sup in soup.select("sup"):
        value = sup.get_text(strip=True)
        if re.fullmatch(r"\[.*\]", value):
            sup.decompose()
        else:
            sup.replace_with("^(" + value + ")")
    levels = {}
    for n, node in enumerate(
        soup.select("h1,h2,h3,h4,h5,h6,p,ul,ol,blockquote,table,.warning"), 1
    ):
        if node.find_parent(["ul", "ol", "blockquote", "table"]) or node.find_parent(
            class_="warning"
        ):
            continue
        body = clean(node.get_text(" ", strip=True))
        if node.name.startswith("h"):
            if body.casefold() in (
                "references",
                "other websites",
                "external links",
                "notes",
                "sources",
                "related pages",
                "see also",
            ):
                break
            levels = {k: v for k, v in levels.items() if k < node.name}
            levels[node.name] = body
        elif 25 <= len(body) <= 65536:
            yield evidence(asset, path, title, " / ".join(levels.values()), n, body)
        elif len(body) > 65536:
            warn("Oversized block omitted in " + title)


class Reader:
    def __init__(self, path, digest):
        self.archive = Archive(str(path))
        self.digest = digest

    def lookup(self, q):
        a = self.archive
        paths = []
        for title in dict.fromkeys(
            [
                q,
                q[:1].upper() + q[1:],
                q.title(),
                (keywords(q) or words(q))[0].capitalize(),
            ]
        ):
            if a.has_entry_by_title(title):
                paths.append(a.get_entry_by_title(title).path)
        if a.has_fulltext_index:
            try:
                query = Query()
                parts = re.findall(r'"[^"]+"|[^\s"]+', q)
                escaped = " ".join(
                    '"' + " ".join(words(p)) + '"' for p in parts if words(p)
                )
                (getattr(query, "set_query", None) or query.setQuery)(escaped)
                searcher = Searcher(a)
                result = searcher.search(query)
                paths.extend(
                    (getattr(result, "get_results", None) or result.getResults)(0, 5)
                )
            except Exception:
                warn("Full-text search failed. Using exact titles only.")
        else:
            warn("Missing index. Using exact titles only.")
        out = []
        budget = 4000000
        for path in list(dict.fromkeys(paths))[:5]:
            try:
                entry = a.get_entry_by_path(path)
                seen = set()
                while entry.is_redirect:
                    if entry.path in seen or len(seen) >= 8:
                        raise ValueError()
                    seen.add(entry.path)
                    entry = entry.get_redirect_entry()
                item = entry.get_item()
                if item.size > min(budget, 1500000):
                    raise ValueError()
                budget -= item.size
                out.extend(
                    extract(
                        bytes(item.content).decode("utf8", "replace"),
                        self.digest,
                        entry.path,
                        clean(entry.title),
                    )
                )
            except Exception:
                warn("Skipped unreadable or oversized entry " + str(path))
        return out


class Fixture:
    def __init__(self, articles):
        self.articles = articles

    def lookup(self, q):
        return [
            p
            for title, html in self.articles.items()
            for p in extract(html, "synthetic", title, title)
        ]
