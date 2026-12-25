import json
import pytest
from field import config
from field.chat import Chat
from field.memory import Memory, compact
from field.computing import calculator, python_snippet
from field.inference import Client
from field.schemas import Evidence


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "state", tmp_path)
    return config.connect()


def blocked():
    pytest.fail("unexpected model call")


class Fake:
    def __init__(self, action, content):
        self.payload = dict(action=action, content=content)

    def post(self, path, data):
        assert path == "/apply-template"
        self.messages = data["messages"]
        return dict(prompt="test")

    def count(self, prompt):
        return 10

    def complete(self, prompt, schema, limit):
        assert set(schema["properties"]["action"]["enum"]) == {
            "reply",
            "calculator",
            "python_snippet",
            "wiki_search",
        }
        return json.dumps(self.payload)


def test_chat_restart(db):
    fake = Fake("reply", "Understood")
    Chat(db, start=lambda: fake).send("I like teal")
    chat = Chat(config.connect(), start=lambda: fake)
    assert chat.send("What color do I like?") == "Understood"
    assert fake.messages[1]["content"] == "I like teal"
    assert fake.messages[2]["content"] == "Understood"
    assert Memory(db, "other").history() == []
    chat.memory.clear()
    assert Memory(db, "main").history("teal") == []


def test_compaction(db):
    m = Memory(db, "main")
    m.save("My bicycle is red", "Yes")
    for i in range(12):
        m.save("unrelated " + str(i), "x" * 600)
    history = m.history("bicycle")
    assert history[0].parts[0].content == "My bicycle is red"
    assert len(history) == 6
    m.save("last question", "yes")
    messages = m.history(recent=14)[:-1]
    result = compact(messages)
    assert len(result) < len(messages)
    assert result[-1].parts[0].content == "last question"
    assert len(result) % 2 == 1


def test_forced(db):
    chat = Chat(db, start=blocked)
    assert chat.send("/calc 1+2*3") == "7"
    assert chat.send("/py print(sum(range(7)))").endswith("21")
    assert chat.send("3**3") == "27"
    assert chat.send("earthquake") == ""
    assert len(chat.memory.history(recent=10)) == 6


def test_automatic_tools(db):
    fake = Fake("calculator", "9*9")
    chat = Chat(db, start=lambda: fake)
    assert chat.send("What is nine times nine?") == "81"
    fake.payload = dict(action="wiki_search", content="compass")
    assert chat.send("What is a compass?") == ""
    assert "No matching" in chat.memory.history()[-1].parts[0].content


def test_sandbox():
    assert calculator('open("test.py")') == "Arithmetic only."
    assert python_snippet('open("test.py").read()').startswith("Python stopped")
    assert python_snippet("import socket").startswith("Python stopped")
    assert python_snippet("while True: pass").startswith("Python stopped")


def test_multi_claim(monkeypatch):
    client = Client("fake")
    monkeypatch.setattr("field.inference.assemble", lambda *a: ([], 2))

    def complete(prompt, schema, limit):
        assert limit >= 400 and schema["properties"]["claims"]["maxItems"] >= 3
        return json.dumps(
            dict(
                status="answered",
                claims=[
                    dict(text="A compass uses magnetism.", sources=["E1"]),
                    dict(text="A compass has 999 parts.", sources=["E2"]),
                    dict(text="The needle points north.", sources=["E2"]),
                ],
            )
        )

    monkeypatch.setattr(client, "complete", complete)
    texts = ["A compass uses magnetism.", "The needle points north."]
    hits = [
        Evidence(
            id=str(i),
            asset="test",
            path="test",
            heading="",
            title="Compass",
            start=1,
            end=1,
            text=t,
        )
        for i, t in enumerate(texts)
    ]
    assert [c.text for c in client.answer("why", hits)[0].claims] == texts


def test_causal_connective_is_not_a_citation():
    from field.validation import validate, check_support
    from types import SimpleNamespace

    passages = [
        SimpleNamespace(text=t)
        for t in (
            "A compass is a navigational tool that uses magnetism. It has an arrow which points in the direction of the North Magnetic Pole.",
            "At any other place on earth, the magnetic field points to the North Magnetic Pole. This is why a compass works to find where north is.",
            "Because the North Magnetic Pole is different from the North Pole, a compass does not always point straight north.",
        )
    ]
    answer = validate(
        json.dumps(
            dict(
                status="answered",
                claims=[
                    dict(
                        text="A compass points north because it is a navigational tool that uses magnetism to align its arrow with the magnetic field, which points toward the North Magnetic Pole.",
                        sources=["E1", "E2"],
                    )
                ],
            )
        ),
        3,
    )
    assert check_support(answer, passages) == answer


def test_coding_help_and_urgent_routing(db):
    fake = Fake("reply", "Use a loop.")
    chat = Chat(db, start=lambda: fake)
    assert chat.send("Help me write Python code") == "Use a loop."
    assert chat.send("Python code for a medical emergency") == ""
    assert len(chat.memory.history()) == 2
