from pathlib import Path

from app.scripts import demo


def test_demo_runs_and_saves_sample(tmp_path, monkeypatch, capsys):
    data_path = tmp_path / "lab_state.json"
    monkeypatch.setattr(demo, "DATA_PATH", data_path)
    demo.main()
    assert "Added:" in capsys.readouterr().out
    assert "987654321" in Path(data_path).read_text()
