import json

from src.load_raw_to_postgres import load_records


def test_load_records_parses_json_files(tmp_path, monkeypatch):
    sample = [
        {
            "message_id": 101,
            "channel_name": "CheMed123",
            "message_date": "2026-06-20T10:00:00",
            "message_text": "Paracetamol 500mg available",
            "has_media": False,
            "image_path": None,
            "views": 120,
            "forwards": 3,
        }
    ]
    f = tmp_path / "CheMed123.json"
    f.write_text(json.dumps(sample), encoding="utf-8")

    records = load_records([f])

    assert len(records) == 1
    assert records[0][0] == 101
    assert records[0][1] == "CheMed123"


def test_load_records_skips_invalid_json(tmp_path):
    bad_file = tmp_path / "broken.json"
    bad_file.write_text("{not valid json", encoding="utf-8")

    records = load_records([bad_file])

    assert records == []
