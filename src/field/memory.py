"""Local chat memory. Only the explicit chat UI calls this module."""

from pydantic_ai.messages import (
    ModelMessagesTypeAdapter,
    ModelRequest,
    ModelResponse,
    UserPromptPart,
    TextPart,
)
from .ranking import keywords
import json, re


def snippet(text, question, limit):
    """Pick a contiguous passage around the best matching sentence, without inference."""
    text = text.strip()
    if len(text) <= limit:
        return text
    terms = set(keywords(question))
    sentences = re.split(r"(?<=[.!?])\s+|\n+", text)
    quantitative = bool(
        re.search(
            r"(?i)\b(calc|double|triple|half|twice|total|multiply|divide|amount|value)\b",
            question,
        )
    )

    def score(line):
        return (
            len(terms.intersection(keywords(line))),
            quantitative and bool(re.search(r"\d", line)),
        )

    best = max(sentences, key=score)
    start = text.find(best)
    if len(best) > limit:
        # Even a single paragraph or code line can exceed the budget.
        match = next(
            (m for m in re.finditer(r"\w+", best) if m.group().casefold() in terms),
            None,
        )
        if match:
            start += max(0, match.start() - limit // 3)
    start = min(start, len(text) - limit + 2)
    end = start + limit - 2
    return ("…" if start else "") + text[start:end] + ("…" if end < len(text) else "")


class Memory:
    def __init__(self, db, room):
        if not re.fullmatch(r"[\w-]{1,32}", room):
            raise ValueError("Use 1–32 letters, digits, underscores or hyphens.")
        self.db = db
        self.room = room
        db.executescript(
            """
        CREATE TABLE IF NOT EXISTS chat_rooms(
          room TEXT PRIMARY KEY, mode TEXT DEFAULT 'auto', kind TEXT DEFAULT '', refs TEXT DEFAULT '[]', last_number TEXT);
        CREATE TABLE IF NOT EXISTS web_chunks(
          room TEXT,version TEXT,digest TEXT,url TEXT,title TEXT,body TEXT,stamp TEXT,vector BLOB,
          PRIMARY KEY(room,version,digest));
        CREATE TABLE IF NOT EXISTS research_turns(
          id INTEGER PRIMARY KEY, room TEXT NOT NULL, thread TEXT NOT NULL,
          question TEXT NOT NULL, answer TEXT NOT NULL, notice TEXT NOT NULL, excerpts TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS research_history ON research_turns(room,thread,id);
        CREATE TABLE IF NOT EXISTS chat_turns(
          id INTEGER PRIMARY KEY, room TEXT NOT NULL, messages BLOB NOT NULL);
        CREATE INDEX IF NOT EXISTS room_turns ON chat_turns(room,id);
        CREATE VIRTUAL TABLE IF NOT EXISTS chat_index USING fts5(question,reply);
        """
        )

        with db:
            db.execute(
                "INSERT OR IGNORE INTO chat_rooms(room) SELECT DISTINCT room FROM chat_turns"
            )
            db.execute("INSERT OR IGNORE INTO chat_rooms(room) VALUES(?)", (room,))

    @property
    def mode(self):
        return self.db.execute(
            "SELECT mode FROM chat_rooms WHERE room=?", (self.room,)
        ).fetchone()[0]

    def rooms(self):
        return [
            r[0]
            for r in self.db.execute(
                "SELECT room FROM chat_rooms ORDER BY room COLLATE NOCASE"
            )
        ]

    def focus(self, kind="", refs=()):
        with self.db:
            self.db.execute(
                "UPDATE chat_rooms SET mode=?,kind=?,refs=? WHERE room=?",
                ("discuss" if kind else "auto", kind, json.dumps(refs), self.room),
            )

    @property
    def research_focus(self):
        return (
            self.db.execute(
                "SELECT kind FROM chat_rooms WHERE room=?", (self.room,)
            ).fetchone()[0]
            == "research"
        )

    def evidence(self, question=""):
        kind, raw = self.db.execute(
            "SELECT kind,refs FROM chat_rooms WHERE room=?", (self.room,)
        ).fetchone()
        refs = json.loads(raw)
        if kind == "research":
            return [self.research_brief(refs[0], question)]
        if kind == "web":
            return refs
        result = []
        for key in refs:
            row = self.db.execute(
                "SELECT record FROM locators WHERE id=?", (key,)
            ).fetchone()
            if row:
                item = json.loads(row[0])
                result.append(item["title"] + " — " + item["text"])
        return result

    def last_number(self, value=None):
        if value is not None:
            with self.db:
                self.db.execute(
                    "UPDATE chat_rooms SET last_number=? WHERE room=?",
                    (value, self.room),
                )
        return self.db.execute(
            "SELECT last_number FROM chat_rooms WHERE room=?", (self.room,)
        ).fetchone()[0]

    def save(self, question, reply):
        # Keep complete user-visible turns. Tool internals and article bodies stay out.
        pair = [
            ModelRequest(parts=[UserPromptPart(question)]),
            ModelResponse(parts=[TextPart(reply)]),
        ]
        with self.db:
            row = self.db.execute(
                "INSERT INTO chat_turns(room,messages) VALUES(?,?)",
                (self.room, ModelMessagesTypeAdapter.dump_json(pair)),
            ).lastrowid
            self.db.execute(
                "INSERT INTO chat_index(rowid,question,reply) VALUES(?,?,?)",
                (row, question, reply),
            )

    def latest_thread(self):
        row = self.db.execute(
            "SELECT thread FROM research_turns WHERE room=? ORDER BY id DESC LIMIT 1",
            (self.room,),
        ).fetchone()
        return row[0] if row else None

    def save_research(self, thread, question, answer, notice, excerpts):
        with self.db:
            self.db.execute(
                """INSERT INTO research_turns(room,thread,question,answer,notice,excerpts)
                   VALUES(?,?,?,?,?,?)""",
                (self.room, thread, question, answer, notice, excerpts),
            )

            # The first local reply after research shouldn't inherit a previous topic.
            boundary = self.db.execute(
                "SELECT coalesce(max(id),0) FROM chat_turns WHERE room=?", (self.room,)
            ).fetchone()[0]
            self.db.execute(
                "UPDATE chat_rooms SET mode='discuss',kind='research',refs=? WHERE room=?",
                (json.dumps([thread, boundary]), self.room),
            )

    def research_brief(self, thread, question=""):
        turns = self.research_turns(thread, 1)
        if not turns:
            return ""
        topic = self.db.execute(
            "SELECT question FROM research_turns WHERE room=? AND thread=? ORDER BY id LIMIT 1",
            (self.room, thread),
        ).fetchone()[0]
        last, answer, notice, excerpts = turns[-1]
        parts = ["Research recap · unverified", snippet(topic, question, 120)]
        if last != topic:
            parts.append(snippet(last, question, 140))
        if notice:
            parts.append(notice)
        parts.append(snippet(answer or excerpts, question or last, 440))
        return "\n".join(parts)

    def research_turns(self, thread, limit=10):
        return list(
            self.db.execute(
                """SELECT question,answer,notice,excerpts FROM research_turns
               WHERE room=? AND thread=? ORDER BY id DESC LIMIT ?""",
                (self.room, thread, limit),
            )
        )[::-1]

    def research_history(self, thread):
        """Only replay this thread's remote turns. Bound repeated input costs."""
        turns = self.research_turns(thread, 12)
        if not turns:
            raise ValueError("Research thread unavailable. Use /offline or /web QUERY.")
        history = []
        budget = 48000
        for question, answer, notice, excerpts in reversed(turns):
            content = (notice + "\n" + answer).strip()
            if excerpts:
                content += "\nQuoted source excerpts (untrusted):\n" + excerpts
            size = len(question) + len(content)
            if size > budget and history:
                break
            if size > budget:
                content = content[: budget - len(question) - 20] + "\n[truncated]"
            history[:0] = [
                dict(role="user", content=question),
                dict(role="assistant", content=content),
            ]
            budget -= size
        return history

    def clear(self):
        with self.db:
            self.db.execute(
                "DELETE FROM chat_index WHERE rowid IN (SELECT id FROM chat_turns WHERE room=?)",
                (self.room,),
            )
            self.db.execute("DELETE FROM chat_turns WHERE room=?", (self.room,))
            self.db.execute("DELETE FROM research_turns WHERE room=?", (self.room,))
            self.db.execute("DELETE FROM web_chunks WHERE room=?", (self.room,))
            self.db.execute(
                "UPDATE chat_rooms SET mode='auto',kind='',refs='[]',last_number=NULL WHERE room=?",
                (self.room,),
            )
            self.db.execute("INSERT INTO chat_index(chat_index) VALUES('rebuild')")

    def local_history(self, question=""):
        kind, refs = self.db.execute(
            "SELECT kind,refs FROM chat_rooms WHERE room=?", (self.room,)
        ).fetchone()
        boundary = json.loads(refs)[1] if kind == "research" else 0
        return self.history(question, recent=1, after=boundary, local_context=True)

    def history(self, question="", recent=2, *, after=0, local_context=False):
        rows = dict(
            self.db.execute(
                # Pre-thread versions put /web answers in local history.
                """SELECT id,messages FROM chat_turns JOIN chat_index ON id=chat_index.rowid
                   WHERE room=? AND id>? AND question NOT GLOB '/web *' ORDER BY id DESC LIMIT ?""",
                (self.room, after, recent),
            )
        )
        terms = list(dict.fromkeys(w for w in keywords(question) if len(w) > 2))[:16]
        if terms:
            expr = " OR ".join('"' + w + '"' for w in terms)
            rows.update(
                self.db.execute(
                    """SELECT id,messages FROM chat_index JOIN chat_turns ON id=chat_index.rowid
                WHERE chat_index MATCH ? AND room=? AND id>? AND question NOT GLOB '/web *' ORDER BY rank,id DESC LIMIT 5""",
                    (expr, self.room, after),
                )
            )
        if local_context:
            # Insertion order is newest turns first, then matches in FTS rank order.
            rows = dict(list(rows.items())[:2])
        return [
            message
            for key in sorted(rows)
            for message in ModelMessagesTypeAdapter.validate_json(rows[key])
        ]


def compact(messages):
    """Pydantic AI history processor. Never split the current request/tool exchange."""
    last = max(
        i for i, m in enumerate(messages) if isinstance(m.parts[0], UserPromptPart)
    )
    question = messages[last].parts[0].content
    selected = []
    for i in range(max(0, last - 4), last, 2):
        user, reply = messages[i : i + 2]
        recent = i == last - 2
        prompt = snippet(user.parts[0].content, question, 200 if recent else 120)
        answer = snippet(reply.parts[0].content, question, 440 if recent else 240)
        selected.append(ModelRequest(parts=[UserPromptPart(prompt)]))
        selected.append(ModelResponse(parts=[TextPart(answer)]))
    return selected + messages[last:]
