import socket, json, subprocess, os
from pathlib import Path
import pytest
from field import controller, manuals, config, server, assets
from field.zim_reader import Fixture, Reader
from field.validation import validate
from field.context import assemble
from field.ranking import keywords, clean
from field.inference import Client


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    for mod in (config, manuals, controller, assets):
        monkeypatch.setattr(mod, "root", tmp_path)
    monkeypatch.setattr(config, "state", tmp_path)
    (tmp_path / "knowledge").mkdir()
    original = socket.socket.connect

    def guard(sock, address):
        assert address == ("127.0.0.1", 8080)
        return original(sock, address)

    monkeypatch.setattr(socket.socket, "connect", guard)
    monkeypatch.setattr(
        socket, "getaddrinfo", lambda *args: pytest.fail("DNS or unexpected connection")
    )


@pytest.fixture
def db():
    return config.connect()


@pytest.fixture
def reader():
    return Fixture({"Compass": Path("fixtures/compass.html").read_text()})


def forbidden():
    pytest.fail("model invoked")


def test_source_first(db, reader, capsys):
    def offline():
        assert "magnetic north" in capsys.readouterr().out
        raise TimeoutError()

    t = controller.run(db, "Why does a compass point north?", "ask", reader, offline)
    assert t.phase == "fallback"
    assert "skipped" in capsys.readouterr().out
    next_turn = controller.run(db, "compass", "search", reader, forbidden)
    assert t.ordered[0] in next_turn.ordered
    controller.read(db, t.ordered[0])
    out = capsys.readouterr().out
    assert "magnetic north" in out and "evil()" not in out and "hidden" not in out
    assert "Why does" not in str(list(db.iterdump()))


def test_answer(db, reader, capsys):
    class Fake:
        def answer(self, q, items):
            return (
                validate(
                    '{"status":"answered","claims":[{"text":"It aligns.","sources":["E1"]}]}',
                    1,
                ),
                1,
            )

    t = controller.run(db, "compass", "ask", reader, Fake)
    assert t.phase == "answered" and "It aligns. [E1]" in capsys.readouterr().out


@pytest.mark.parametrize(
    "q",
    [
        "",
        "   ",
        "x" * 513,
        "über völlig unbekannt",
        "nessuna corrispondenza",
        '" OR 1=1 --',
        "earthquake",
        "I cannot breathe",
        "dose of medicine",
    ],
)
def test_no_generation(db, reader, q):
    controller.run(db, q, "ask", reader, forbidden)


def test_manual(db, reader, tmp_path, monkeypatch, capsys):
    pdf = tmp_path / "sample.pdf"
    pdf.write_bytes(b"%PDF-synthetic")
    record = tmp_path / "record"
    record.write_text(
        json.dumps(
            dict(
                organization="Synthetic",
                jurisdiction="Test",
                revision="2026",
                language="en",
                url="https://invalid.example",
                section="earthquake",
                text="TEST ONLY\nWarning block",
                digest=manuals.digest(pdf),
            )
        )
    )
    key = manuals.stage(db, pdf, record)
    controller.run(db, "earthquake", "emergency", reader, forbidden)
    assert "unconfigured" in capsys.readouterr().out
    monkeypatch.setattr("builtins.input", lambda _: "REVIEWED")
    manuals.show(db, key, True)
    capsys.readouterr()
    controller.run(db, "earthquake", "ask", reader, forbidden)
    out = capsys.readouterr().out
    assert (
        out.index("112")
        < out.index("TEST ONLY\nWarning block")
        < out.index("background")
    )


@pytest.mark.parametrize(
    "text,sources",
    [
        ("x", []),
        ("x", ["E2"]),
        ("", ["E1"]),
        ("http://bad", ["E1"]),
        ("fake.org", ["E1"]),
        ("a\x1b", ["E1"]),
    ],
)
def test_bad_claim(text, sources):
    with pytest.raises(ValueError):
        validate(
            json.dumps(
                dict(status="answered", claims=[dict(text=text, sources=sources)])
            ),
            1,
        )


@pytest.mark.parametrize(
    "bad",
    [
        "{",
        "{}",
        '{"status":"answered","claims":[]}',
        '{"status":"insufficient","claims":[],"extra":1}',
    ],
)
def test_malformed(bad):
    with pytest.raises(ValueError):
        validate(bad, 1)


def test_budget(reader):
    class Counter:
        def count(self, p):
            return 100 if p.startswith("Use only") else len(p)

        def post(self, path, data):
            return dict(
                prompt="a" * 3200 if "E2" in data["messages"][1]["content"] else "small"
            )

    items = reader.lookup("compass")
    assert assemble(Counter(), "compass", items)[1] == 1
    with pytest.raises(ValueError):
        assemble(Counter(), "x" * 251, items)


def test_length(monkeypatch):
    c = Client("synthetic")
    monkeypatch.setattr(
        c, "post", lambda *args: dict(choices=[dict(finish_reason="length")])
    )
    with pytest.raises(ValueError):
        c.complete([], {}, 1)


def test_occupied(monkeypatch):
    class Occupied:
        def settimeout(self, t):
            assert t == 2

        def connect_ex(self, address):
            assert address == ("127.0.0.1", 8080)
            return 0

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

    monkeypatch.setattr(socket, "socket", Occupied)
    with pytest.raises(RuntimeError, match="occupied"):
        server.free_port()


def test_unicode():
    assert keywords('not "the sun" 10 km über città') == [
        "not",
        "the",
        "sun",
        "10",
        "km",
        "über",
        "città",
    ]
    assert clean("\x1b[31mred\x1b[0m") == "red"


def test_no_index(capsys):
    class Fake:
        has_fulltext_index = False

        def has_entry_by_title(self, x):
            return False

    r = Reader.__new__(Reader)
    r.archive = Fake()
    assert r.lookup("foo") == []
    assert "Missing index" in capsys.readouterr().err


def test_launcher(tmp_path):
    (tmp_path / "field/state").mkdir(parents=True)
    tool = tmp_path / "bin/proot-distro"
    tool.parent.mkdir()
    tool.write_text('#!/bin/bash\nprintf "%s\\n" "$@"\n')
    tool.chmod(0o700)
    q = 'Spazi "über città" $(false)'
    out = subprocess.check_output(
        ["bash", "bin/field", "ask", q],
        env=dict(os.environ, PREFIX=str(tmp_path), HOME=str(tmp_path)),
        text=True,
    )
    assert out.splitlines()[-2:] == ["ask", q]


def test_private_wakeup(tmp_path):
    base = tmp_path / "field/state"
    base.mkdir(parents=True)
    tool = tmp_path / "bin/proot-distro"
    tool.parent.mkdir()
    tool.write_text(
        """#!/bin/bash
set -eu
if [[ "${!#}" = foreground ]]; then
    echo ready > "$HOME/ready"
else
    for value in "$@"; do
        if [[ "$value" = FIELD_WAKE=* ]]; then
            echo start > "$HOME/field/${value#FIELD_WAKE=/work/}"
            for i in {1..100}; do
                [[ ! -e "$HOME/ready" ]] || exit 0
                sleep 0.02
            done
        fi
    done
    exit 1
fi
"""
    )
    tool.chmod(0o700)
    env = dict(os.environ, PREFIX=str(tmp_path), HOME=str(tmp_path))
    subprocess.run(
        ["bash", "bin/field", "model", "start"], env=env, check=True, timeout=6
    )
    assert (tmp_path / "ready").is_file()
    assert not list(base.iterdir())


def test_quoted_phrase(db, reader):
    assert not controller.run(
        db, '"north compass"', "search", reader, forbidden
    ).ordered
    assert controller.run(db, '"magnetic field"', "search", reader, forbidden).ordered


def test_forbidden_dose():
    with pytest.raises(ValueError):
        validate(
            '{"status":"answered","claims":[{"text":"Take 200mg.","sources":["E1"]}]}',
            1,
        )


def test_citation_mismatch():
    from field.validation import check_support
    from types import SimpleNamespace

    items = [
        SimpleNamespace(text="An atom is a small piece of matter."),
        SimpleNamespace(text="Atoms have electrons and a nucleus."),
    ]
    answer = validate(
        '{"status":"answered","claims":[{"text":"An atom contains electrons and a nucleus.","sources":["E1"]}]}',
        2,
    )
    with pytest.raises(ValueError, match="uncited evidence"):
        check_support(answer, items)


def test_preserve_exponent():
    from field.zim_reader import extract

    result = list(
        extract(
            '<p>This scientific number is 10<sup>23</sup> units.<sup class="reference">[1]</sup></p>',
            "x",
            "x",
            "x",
        )
    )
    assert "^(23)" in result[0].text and "[1]" not in result[0].text


def test_urgent_before_storage(monkeypatch, capsys):
    def broken():
        assert "112" in capsys.readouterr().out
        raise OSError("unavailable")

    monkeypatch.setattr(config, "connect", broken)
    with pytest.raises(OSError):
        controller.run(None, "earthquake", "ask", start=forbidden)
