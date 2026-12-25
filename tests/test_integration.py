"""Explicit hardware checks. Never download or modify assets."""

import os
import pytest
from field.config import root, active, connect
from field.controller import run
from field.zim_reader import Reader
from field import server


@pytest.mark.skipif(not os.getenv("FIELD_ZIM_TEST"), reason="needs installed ZIM")
def test_real_archive(capsys):
    db = connect()
    asset = active(db, "zim")
    r = Reader(root / asset.path, asset.digest)
    assert r.archive.has_fulltext_index
    t = run(
        db,
        "Why does a compass point north?",
        "search",
        r,
        lambda: pytest.fail("started model"),
    )
    assert t.ordered and "magnetic field" in capsys.readouterr().out


@pytest.mark.skipif(not os.getenv("FIELD_MODEL_TEST"), reason="loads local GGUF")
def test_real_model(capsys):
    db = connect()
    assert not server.running()
    try:
        t = run(db, "Why does a compass point north?", "ask")
        assert t.phase == "answered"
        assert capsys.readouterr().out.count("[E") >= 2
    finally:
        server.stop()
