from pathlib import Path
import pytest
from tinydb import TinyDB
from production_line import ProductionLine
from simulation import PharmaLine


def test_pharmaline_implements_facade():
    line = PharmaLine()
    assert isinstance(line, ProductionLine)


def test_load_missing_db_raises():
    line = PharmaLine()
    with pytest.raises(FileNotFoundError):
        line.load("data/does_not_exist.json")


def test_load_empty_config_raises(tmp_path: Path):
    db_path = tmp_path / "empty_config.json"
    db = TinyDB(db_path)
    db.table("config")
    db.close()

    line = PharmaLine()
    with pytest.raises(ValueError):
        line.load(str(db_path))


def test_load_resets_tick_and_sorts_stations(tmp_path: Path):
    db_path = tmp_path / "valid.json"
    db = TinyDB(db_path)
    db.table("config").insert({"team_number": "T01"})
    db.table("stations").insert_multiple([
        {
            "station_id": "S2",
            "position": 2,
            "type": "blister",
            "processing_time": 2,
            "cleaning_time": 1,
            "buffer_capacity": 4,
        },
        {
            "station_id": "S1",
            "position": 1,
            "type": "press",
            "processing_time": 3,
            "cleaning_time": 2,
            "buffer_capacity": None,
        },
    ])
    db.table("products").insert({"product_id": "P1"})
    db.table("raw_batches").insert({
        "batch_no": "B1",
        "material_id": "M1",
        "quantity": 10,
        "expiry_tick": 50,
    })
    db.table("orders").insert({
        "order_no": 1,
        "product_id": "P1",
        "quantity": 5,
        "arrival_tick": 0,
        "due_tick": 20,
    })
    db.close()

    line = PharmaLine()
    line.tick = 12
    line.load(str(db_path))

    assert line.tick == 0
    assert line.team_number == "T01"
    assert [s["station_id"] for s in line.stations] == ["S1", "S2"]