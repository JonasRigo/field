from unittest.mock import Mock
import pytest
from field import inference, server, assets, config
from field.zim_reader import Reader
from field.ranking import clean
from field.schemas import Asset
from pathlib import Path
import json


@pytest.mark.parametrize("status,size", [(302, 3), (500, 3), (200, 1048577)])
def test_bound_transport(monkeypatch, status, size):
    response = Mock(status=status)
    response.read.return_value = b"x" * size
    conn = Mock()
    conn.getresponse.return_value = response

    def connect(host, port, timeout):
        assert (host, port) == ("127.0.0.1", 8080)
        return conn

    monkeypatch.setattr(inference.http.client, "HTTPConnection", connect)
    monkeypatch.setenv("HTTP_PROXY", "https://invalid.example")
    with pytest.raises((RuntimeError, ValueError)):
        inference.Client("fake").post("/tokenize", {})
    conn.request.assert_called_once()
    conn.close.assert_called_once()


def test_bad_update(tmp_path, monkeypatch):
    (tmp_path / "app").mkdir()
    (tmp_path / "knowledge").mkdir()
    data = json.loads(Path("assets.json").read_text())
    data["zim"]["size"] = 3
    (tmp_path / "app/assets.json").write_text(json.dumps(data))
    file = tmp_path / data["zim"]["path"]
    Path(str(file) + ".part").write_bytes(b"bad")
    monkeypatch.setattr(config, "state", tmp_path)
    monkeypatch.setattr(assets, "root", tmp_path)
    db = config.connect()
    db.execute("INSERT INTO assets VALUES ('prior','zim','original',1)")
    with pytest.raises(ValueError, match="SHA-256"):
        assets.fetch(db, "zim")
    assert db.execute("SELECT record FROM assets WHERE active=1").fetchone() == (
        "original",
    )
    assert not file.exists()


def test_cycle(capsys):
    r = Reader.__new__(Reader)
    a = r.archive = Mock(has_fulltext_index=False)
    entry = Mock(is_redirect=True, path="loop")
    entry.get_redirect_entry.return_value = entry
    a.get_entry_by_title.return_value = entry
    a.get_entry_by_path.return_value = entry
    assert r.lookup("loop") == []
    assert "Skipped" in capsys.readouterr().err


def test_unprotected_local_service(monkeypatch):
    monkeypatch.setattr(server.Client, "post", lambda *args: {})
    with pytest.raises(RuntimeError, match="authentication"):
        server.check_auth()
