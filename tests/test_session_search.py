import json
from click.testing import CliRunner
from free_code import sessions, cli


def test_local_search(tmp_path, monkeypatch):
    monkeypatch.setattr(sessions, "SESSIONS_DIR", tmp_path)
    monkeypatch.setattr(cli, "get_project_root", lambda: tmp_path)
    for key, project in [("chat", tmp_path), ("other", tmp_path / "other")]:
        sessions.save(key, project, "example", [
            {"role": "user", "content": "initial"},
            {"role": "assistant", "content": "hidden"},
            {"role": "user", "content": "[Tool result for read]: hidden"},
            {"role": "user", "content": "Réparer le projet"},
        ])
    assert not sessions.list_sessions(search="hidden")
    result = CliRunner().invoke(cli.main, ["sessions", "--search", "RÉPARER", "--json"])
    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert len(data) == 1 and data[0]["id"] == "chat"
    assert "messages" not in data[0]
    assert len(sessions.list_sessions(search="projet")) == 2
    assert sessions.load("ch*") is None
    assert sessions.save("../x", tmp_path, "model", [{}]) is None
