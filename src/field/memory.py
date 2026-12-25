"""Local chat memory. Only the explicit chat UI calls this module."""

from pydantic_ai.messages import (
    ModelMessagesTypeAdapter,
    ModelRequest,
    ModelResponse,
    UserPromptPart,
    TextPart,
)
from .ranking import keywords


class Memory:
    def __init__(self, db, room):
        self.db = db
        self.room = room
        db.executescript(
            """
        CREATE TABLE IF NOT EXISTS chat_turns(
          id INTEGER PRIMARY KEY, room TEXT NOT NULL, messages BLOB NOT NULL);
        CREATE INDEX IF NOT EXISTS room_turns ON chat_turns(room,id);
        CREATE VIRTUAL TABLE IF NOT EXISTS chat_index USING fts5(question,reply);
        """
        )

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

    def clear(self):
        with self.db:
            self.db.execute(
                "DELETE FROM chat_index WHERE rowid IN (SELECT id FROM chat_turns WHERE room=?)",
                (self.room,),
            )
            self.db.execute("DELETE FROM chat_turns WHERE room=?", (self.room,))
            self.db.execute("INSERT INTO chat_index(chat_index) VALUES('rebuild')")

    def history(self, question="", recent=2):
        rows = dict(
            self.db.execute(
                "SELECT id,messages FROM chat_turns WHERE room=? ORDER BY id DESC LIMIT ?",
                (self.room, recent),
            )
        )
        terms = list(dict.fromkeys(w for w in keywords(question) if len(w) > 2))[:16]
        if terms:
            expr = " OR ".join('"' + w + '"' for w in terms)
            rows.update(
                self.db.execute(
                    """SELECT id,messages FROM chat_index JOIN chat_turns ON id=chat_index.rowid
                WHERE chat_index MATCH ? AND room=? ORDER BY rank,id DESC LIMIT 5""",
                    (expr, self.room),
                )
            )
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
    selected = []
    budget = 3600
    for i in range(last - 2, -1, -2):
        pair = messages[i : i + 2]
        size = sum(len(m.parts[0].content) for m in pair)
        if size <= budget:
            selected[:0] = pair
            budget -= size
    return selected + messages[last:]
