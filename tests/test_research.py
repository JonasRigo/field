import json
from unittest.mock import Mock
import pytest
from field import config, research
from field.chat import Chat
from field.memory import Memory


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "state", tmp_path)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    return config.connect()


def blocked(*args, **kwargs):
    pytest.fail("unexpected model or network call")


def citation(url, body):
    return {
        "type": "url_citation",
        "url_citation": {"url": url, "title": "Source", "content": body},
    }


def test_rooms_and_numbers(db):
    c = Chat(db, start=blocked)
    assert c.send("/calc 50/2") == "25.0"
    c.send("/discuss")
    c.send("/room study")
    assert c.memory.mode == "auto"
    assert c.memory.last_number() is None
    assert "* study" in c.send("/rooms")
    c.send("/room -")
    assert c.memory.mode == "discuss"
    assert float(c.send("/calc ans*2")) == 50
    c.memory.clear()
    assert c.memory.mode == "auto" and c.memory.last_number() is None


def test_room_context_and_followup(db):
    fake = Mock()
    fake.post.return_value = {"prompt": "rendered"}
    fake.count.return_value = 200
    fake.complete.return_value = json.dumps(dict(action="calculator", content="50*2"))
    db.execute(
        "INSERT INTO locators VALUES(?,?)",
        (
            "ref",
            json.dumps(dict(title="Glacier", text="Ice moves 50 metres per year.")),
        ),
    )
    c = Chat(db, start=lambda: fake)
    c.memory.focus("wiki", ["ref"])
    assert c.send("How far in two years?") == "50*2 = 100"
    prompt, schema, _ = fake.complete.call_args.args
    assert "50 metres" in prompt[-1]["content"]
    assert schema["properties"]["action"]["enum"] == ["reply", "calculator"]
    fake.complete.return_value = json.dumps(dict(action="reply", content="It slides."))
    assert Chat(db, start=lambda: fake).send("Explain why.") == "It slides."
    c.send("/auto")
    assert not c.memory.evidence()


def test_web_not_automatic(db, monkeypatch):
    monkeypatch.setattr(research, "request", blocked)
    c = Chat(db, start=blocked)
    with pytest.raises(RuntimeError, match="/key"):
        c.send("/web latest space research")
    c.key = "fake"
    assert c.send("/web earthquake") == ""
    assert not c.memory.history()
    assert c.send("5+2") == "7"


def test_transport(monkeypatch):
    conn = Mock()
    factory = Mock(return_value=conn)
    monkeypatch.setattr(research.http.client, "HTTPSConnection", factory)
    response = conn.getresponse.return_value
    response.status = 302
    with pytest.raises(RuntimeError, match="302"):
        research.request("ice", "fake")
    factory.assert_called_once_with("openrouter.ai", timeout=75)
    method, path, raw, headers = conn.request.call_args.args
    assert path == "/api/v1/chat/completions" and method == "POST"
    body = json.loads(raw)
    assert body["messages"][-1] == dict(role="user", content="ice")
    assert len(body["messages"]) == 2 and body["plugins"][0]["engine"] == "exa"
    assert "fake" not in str(body)
    assert headers["Authorization"] == "Bearer fake"
    conn.request.assert_called_once()


@pytest.mark.skipif(not research.DIRECTORY.exists(), reason="optional MiniLM model")
def test_real_local_retrieval(db, monkeypatch):
    message = dict(
        content="Unverified summary",
        annotations=[
            citation(
                "https://example.org/ice",
                "A glacier is a moving mass of ice on land. Gravity makes it flow downhill.",
            ),
            citation(
                "https://example.org/music",
                "A violin is a wooden stringed instrument used in classical orchestras.",
            ),
            citation(
                "javascript:invalid", "This source is invalid and should be rejected."
            ),
        ],
    )
    search = Mock(return_value=message)
    monkeypatch.setattr(research, "request", search)
    c = Chat(db, start=blocked)
    c.key = "private-placeholder"
    c.memory.save("do not transmit this", "private chat")
    result = c.send("/web glacial movement")
    search.assert_called_once_with("glacial movement", c.key)
    assert "example.org/ice" in result
    assert db.execute("SELECT COUNT(*) FROM web_chunks").fetchone()[0] == 2
    assert "private-placeholder" not in str(list(db.iterdump()))
    assert not db.execute(
        "SELECT 1 FROM web_chunks WHERE body LIKE '%summary%'"
    ).fetchone()
    monkeypatch.setattr(research, "request", blocked)
    c = Chat(config.connect(), start=blocked)
    assert "example.org/music" in c.send("/recall instruments played with a bow")
    assert "example.org/music" in c.memory.evidence()[0]
    c.switch("travel")
    assert "No matching" in c.send("/recall violin")
    c.switch("-")
    c.memory.clear()
    assert not db.execute("SELECT 1 FROM web_chunks").fetchone()
    assert not c.memory.evidence()


def test_no_key_in_turns(db):
    c = Chat(db, start=blocked)
    for line in ("/key secret-placeholder", "sk-or-fake-placeholder"):
        with pytest.raises(ValueError):
            c.send(line)
    assert "placeholder" not in str(list(db.iterdump()))


def test_no_fabricated_web_evidence(db):
    Memory(db, "main")
    embed = Mock()
    lib = research.Library(db, "main", embed)
    assert (
        lib.ingest(
            dict(
                content="Only a summary",
                annotations=[citation("https://example.org", "")],
            )
        )
        == 0
    )
    embed.encode.assert_not_called()


def test_web_api_shape(monkeypatch):
    conn = Mock()
    monkeypatch.setattr(research.http.client, "HTTPSConnection", lambda *a, **k: conn)
    response = conn.getresponse.return_value
    response.status = 200
    message = dict(
        content="Summary",
        annotations=[
            citation(
                "https://example.org",
                "A sufficiently long synthetic passage for local testing.",
            )
        ],
    )
    response.read.return_value = json.dumps(
        dict(choices=[dict(message=message, finish_reason="stop")])
    ).encode()
    assert research.request("query", "placeholder") == message
    conn.close.assert_called_once()


def test_key_persistence_and_clear(db, monkeypatch):
    from field import credentials

    monkeypatch.setenv("OPENROUTER_API_KEY", "fallback")
    credentials.save("first")
    path = config.state / "openrouter.key"
    assert path.stat().st_mode & 0o777 == 0o600
    credentials.save("replacement-secret")
    assert credentials.resolve() == "replacement-secret"
    with pytest.raises(ValueError):
        credentials.save("invalid\nkey")
    assert credentials.saved() == "replacement-secret"
    assert "replacement-secret" not in str(list(db.iterdump()))
    path.chmod(0o644)
    with pytest.raises(RuntimeError):
        credentials.saved()
    credentials.clear()
    assert not path.exists()
    assert credentials.resolve() == "fallback"


def test_partial_results_and_budget(monkeypatch):
    monkeypatch.delenv("FIELD_OPENROUTER_MODEL", raising=False)
    conn = Mock()
    monkeypatch.setattr(research.http.client, "HTTPSConnection", lambda *a, **k: conn)
    response = conn.getresponse.return_value
    response.status = 200
    excerpt = citation(
        "https://example.org",
        "A sufficiently long synthetic passage for local testing.",
    )
    response.read.return_value = json.dumps(
        dict(
            choices=[
                dict(
                    finish_reason="length",
                    message=dict(
                        content="Partial", annotations=[excerpt], reasoning="hidden"
                    ),
                )
            ]
        )
    ).encode()
    message = research.request("explain the Bethe-Salpeter equation", "placeholder")
    assert message["content"] == "Partial" and "token limit" in message["_notice"]
    assert "hidden" not in str(message)
    assert list(research.sources(message))[0][0] == "https://example.org"
    body = json.loads(conn.request.call_args.args[2])
    assert body["reasoning"]["effort"] == "low" and body["max_tokens"] == 4096
    conn.request.assert_called_once()


@pytest.mark.parametrize(
    "reason,detail",
    [
        ("content_filter", "filtered"),
        ("error", "failed"),
        ("tool_calls", "tool call"),
        ("length", "token limit"),
    ],
)
def test_finish_diagnostics(reason, detail):
    with pytest.raises(RuntimeError, match=detail):
        research.parse_response({"choices": [{"finish_reason": reason, "message": {}}]})


def test_partial_source_only():
    excerpt = citation(
        "https://example.org", "Long enough to supply a source without an answer."
    )
    result = research.parse_response(
        {
            "choices": [
                {
                    "finish_reason": "length",
                    "message": {"content": None, "annotations": [excerpt]},
                }
            ]
        }
    )
    assert "excerpts only" in result["_notice"]
    assert list(research.sources(result))


def test_research_thread_boundaries(db, monkeypatch):
    source = citation(
        "https://example.org/glaciers", "Glaciers flow downhill under gravity."
    )
    provider = Mock(
        side_effect=[
            dict(content="Gravity drives flow.", annotations=[source]),
            dict(content="Detailed explanation"),
            dict(content="New sources"),
            dict(content="After restart"),
            dict(content="New topic"),
        ]
    )
    monkeypatch.setattr(research, "request", provider)
    monkeypatch.setattr(research, "Library", Mock())
    chat = Chat(db, start=blocked)
    chat.key = "placeholder"
    chat.memory.save("secret local question", "private answer")
    chat.memory.save("/web legacy", "legacy remote answer")
    chat.send("/web glacial flow")
    assert "ONLINE" in chat.mode
    assert chat.send("/calc 17*3") == "51"
    chat.send("/save personal context")
    assert "Detailed explanation" in chat.send("Explain that in detail")
    follow = provider.call_args.kwargs
    assert not follow["search"]
    assert follow["history"][0]["content"] == "glacial flow"
    assert "Gravity drives flow." in follow["history"][1]["content"]
    assert "Glaciers flow downhill" in follow["history"][1]["content"]
    chat.send("/web find another example")
    assert provider.call_args.kwargs["search"]
    assert len(provider.call_args.kwargs["history"]) == 4
    assert all(
        term not in str(provider.call_args_list)
        for term in ["private answer", "personal context", "17*3", "legacy"]
    )
    assert "remote answer" not in str(chat.memory.history("legacy"))
    assert "Gravity drives" not in str(chat.memory.history("gravity"))
    chat.send("/room second")
    assert "No saved research" in chat.send("/resume")
    chat.send("/room -")
    assert "ONLINE" not in chat.mode
    assert chat.send("6*7") == "42"
    chat.send("/resume")
    assert "ONLINE" in chat.mode
    chat = Chat(config.connect(), start=blocked)
    chat.key = "dummy"
    assert chat.send("6*7") == "42"
    chat.send("/resume")
    assert provider.call_count == 3
    assert "After restart" in chat.send("continue")
    assert len(provider.call_args.kwargs["history"]) == 6
    chat.send("/offline")
    assert chat.send("5+2") == "7"
    chat.send("/web new topic")
    provider.assert_called_with("new topic", "dummy")
    chat.send("/auto")
    assert "ONLINE" not in chat.mode
    chat.memory.clear()
    assert not db.execute("SELECT 1 FROM research_turns").fetchone()
    assert "No saved research" in chat.send("/resume")


def test_discussion_transport(monkeypatch):
    conn = Mock()
    monkeypatch.setattr(research.http.client, "HTTPSConnection", lambda *a, **k: conn)
    response = conn.getresponse.return_value
    response.status = 200
    response.read.return_value = (
        b'{"choices":[{"finish_reason":"stop","message":{"content":"OK"}}]}'
    )
    history = [
        dict(role="user", content="topic"),
        dict(role="assistant", content="reply"),
    ]
    research.request("why?", "dummy", history=history, search=False)
    body = json.loads(conn.request.call_args.args[2])
    assert "plugins" not in body
    assert body["messages"][1:-1] == history
    assert body["messages"][-1]["content"] == "why?"


def test_research_failure_and_safety(db, monkeypatch):
    provider = Mock(
        side_effect=[
            RuntimeError("unavailable"),
            dict(content="Short answer", _notice="partial"),
            RuntimeError("failed"),
        ]
    )
    monkeypatch.setattr(research, "request", provider)
    monkeypatch.setattr(research, "Library", Mock())
    chat = Chat(db, start=blocked)
    chat.key = "dummy"
    with pytest.raises(RuntimeError, match="unavailable"):
        chat.send("/web initial")
    assert not chat.thread
    chat.send("/web retry")
    with pytest.raises(ValueError, match="Incomplete"):
        chat.send("/save")
    with pytest.raises(RuntimeError, match="failed"):
        chat.send("continue")
    assert len(chat.memory.research_turns(chat.thread)) == 1
    for q in ("/unknown command", "contains sk-or-dummy", "/key secret"):
        with pytest.raises(ValueError):
            chat.send(q)
    assert chat.send("earthquake") == ""
    assert not chat.thread
    assert provider.call_count == 3


def test_research_context_budget(db):
    m = Memory(db, "main")
    for n in range(20):
        m.save_research("abc", str(n), "a" * 8000, "", "")
    history = m.research_history("abc")
    assert history[-2]["content"] == "19"
    assert sum(len(msg["content"]) for msg in history) <= 48000
    assert [msg["role"] for msg in history] == ["user", "assistant"] * (
        len(history) // 2
    )


@pytest.mark.skipif(not research.DIRECTORY.exists(), reason="optional MiniLM model")
def test_save_and_use_knowledge_offline(db, monkeypatch):
    note = "Titan's lakes contain liquid methane and ethane."
    provider = Mock(
        side_effect=[dict(content="Exploration of Saturn"), dict(content=note)]
    )
    monkeypatch.setattr(research, "request", provider)
    chat = Chat(db, start=blocked)
    chat.key = "dummy"
    chat.send("/web moons of Saturn")
    chat.send("What is in Titan's lakes?")
    assert "unverified" in chat.send("/save")
    assert "User note" in chat.send("/save Glaciers flow slowly downhill.")
    assert provider.call_count == 2
    monkeypatch.setattr(research, "request", blocked)
    fake = Mock()
    fake.post.return_value = {"prompt": "rendered"}
    fake.count.return_value = 200
    fake.complete.return_value = json.dumps(
        dict(action="reply", content="Methane and ethane.")
    )
    local = Chat(config.connect(), start=lambda: fake)
    local.send("What do Titan's lakes contain?")
    prompt = fake.complete.call_args.args[0]
    assert note in prompt[-1]["content"] and "unverified" in str(prompt)
    assert "Exploration of Saturn" not in str(prompt)
    local.send("/resume")
    assert "User note" in local.send("/recall glacier flow")
    assert not local.thread
    assert "Generated research note" in local.send("/recall lakes on Titan")
    assert "No matching" in Chat(db, "other", start=blocked).send("/recall Titan")


def test_local_resume_after_large_research(db):
    local = Chat(db, start=blocked)
    local.memory.save("yesterday", "ancient context")
    local.memory.last_number("12")
    text = "Background. " * 1200 + "The glacier moves 21 metres each year."
    local.memory.save_research("abc", "Glacial motion", text, "", "")
    fake = Mock()
    fake.post.return_value = {"prompt": "rendered"}
    fake.count.return_value = 200
    fake.complete.return_value = json.dumps(dict(action="calculator", content="21*2"))
    chat = Chat(config.connect(), start=lambda: fake)
    assert not chat.thread
    assert chat.send("How far does the glacier move in two years?") == "21*2 = 42"
    prompt = fake.complete.call_args.args[0]
    assert len(prompt) == 2
    assert "Last calculator result: 12" in prompt[0]["content"]
    assert (
        "21 metres" in prompt[-1]["content"] and "unverified" in prompt[-1]["content"]
    )
    assert len(prompt[-1]["content"]) < 850
    assert chat.memory.research_turns("abc")[0][1] == text
    assert chat.memory.local_history()[-1].parts[0].content == "21*2 = 42"
    assert chat.memory.history()[1].parts[0].content == "ancient context"
    chat.send("/auto")
    assert not chat.memory.evidence()


def test_local_room_recap_preserves_ranked_and_recent_turn(db):
    c = Chat(db, start=blocked)
    long_reply = "Other detail. " * 900 + "A jade bicycle has a 17 kg frame."
    c.memory.save("My measurements", long_reply)
    for i in range(10):
        c.memory.save(f"old note {i}", "unrelated")
    c.memory.save("recent " * 400, "Latest. " * 500)
    fake = Mock()
    fake.post.return_value = {"prompt": "rendered"}
    fake.count.return_value = 100
    fake.complete.return_value = json.dumps(dict(action="reply", content="17 kg"))
    local = Chat(config.connect(), "other", start=lambda: fake)
    local.send("/room main")
    local.send("What is the weight of the jade bicycle frame?")
    history = fake.complete.call_args.args[0][1:-1]
    assert len(history) == 4
    assert sum(len(m["content"]) for m in history) <= 1000
    assert "17 kg" in history[1]["content"] and "Latest" in history[-1]["content"]
    assert local.memory.history("jade")[1].parts[0].content == long_reply


def test_tui_mode_switches(db, monkeypatch, capsys):
    from field.chat import tui

    monkeypatch.setenv("OPENROUTER_API_KEY", "fake")
    monkeypatch.setattr(research, "Library", Mock())
    request = Mock(return_value=dict(content="An explanation"))
    monkeypatch.setattr(research, "request", request)
    lines = iter(
        [
            "/web glaciers",
            "continue",
            "/history",
            "/offline",
            "/resume",
            "/forget yes",
            "/quit",
        ]
    )
    labels = []

    def prompt(label):
        labels.append(label)
        return next(lines)

    monkeypatch.setattr("builtins.input", prompt)
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    tui(db)
    assert ["ONLINE $" in label for label in labels] == [
        False,
        True,
        True,
        True,
        False,
        True,
        False,
    ]
    assert request.call_count == 2
    assert "You  continue" in capsys.readouterr().out
    assert not Memory(db, "main").latest_thread()
