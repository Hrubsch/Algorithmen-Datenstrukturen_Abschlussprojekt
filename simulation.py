from pathlib import Path
from tinydb import TinyDB
from production_line import ProductionLine


class PharmaLine(ProductionLine):
    def __init__(self) -> None:
        self._reset_state()

    def _reset_state(self) -> None:
        self.team_number: str = ""
        self.tick: int = 0
        self.stations: list[dict] = []
        self.buffers: dict[str, dict] = {}
        self.products: dict[str, dict] = {}
        self.raw_material_store: list[dict] = []
        self.orders: list[dict] = []
        self.finished_goods_store: dict = {"count": 0, "per_order": {}}
        self.units_started: int = 0
        self.raw_material_withdrawn: int = 0
        self._station_work_ticks: dict[str, int] = {}
        self._any_cleaning_ticks: int = 0

    def load(self, db_path: str) -> None:
        path = Path(db_path)
        if not path.exists():
            raise FileNotFoundError(f"Datenbank nicht gefunden: {db_path}")

        self._reset_state()
        db = TinyDB(path)
        try:
            config_rows = db.table("config").all()
            station_rows = db.table("stations").all()
            product_rows = db.table("products").all()
            batch_rows = db.table("raw_batches").all()
            order_rows = db.table("orders").all()
        finally:
            db.close()

        if not config_rows:
            raise ValueError("Ungültige Konfiguration: Tabelle 'config' ist leer.")
        self.team_number = str(config_rows[0].get("team_number", ""))

        # TODO: Konfigurationsprüfung vervollständigen (z. B. Positionen, Puffer, Pflichtstationen)
        built_stations = [s for s in station_rows if s.get("position") is not None]
        built_stations.sort(key=lambda s: s["position"])

        self.stations = [
            {
                "station_id": s["station_id"],
                "position": s["position"],
                "type": s["type"],
                "processing_time": s["processing_time"],
                "cleaning_time": s["cleaning_time"],
                "buffer_capacity": s.get("buffer_capacity"),
                "state": "WAITING",
                "unit_id": None,
                "order_no": None,
                "product_id": None,
                "remaining_time": 0,
                "_last_product_id": None,
                "_worked_this_tick": False,
            }
            for s in built_stations
        ]

        for s in self.stations:
            self._station_work_ticks[s["station_id"]] = 0
            if s["type"] != "press":
                self.buffers[s["station_id"]] = {
                    "capacity": s["buffer_capacity"],
                    "unit_ids": [],
                }

        self.products = {p["product_id"]: dict(p) for p in product_rows}
        self.raw_material_store = sorted(
            [
                {
                    "batch_no": b["batch_no"],
                    "material_id": b["material_id"],
                    "quantity": b["quantity"],
                    "expiry_tick": b["expiry_tick"],
                    "locked": False,
                }
                for b in batch_rows
            ],
            key=lambda b: b["batch_no"],
        )
        self.orders = sorted(
            [
                {
                    "order_no": o["order_no"],
                    "product_id": o["product_id"],
                    "quantity": o["quantity"],
                    "to_start": o["quantity"],
                    "finished": 0,
                    "arrival_tick": o["arrival_tick"],
                    "due_tick": o["due_tick"],
                    "finish_tick": None,
                    "status": "pending",
                }
                for o in order_rows
            ],
            key=lambda o: o["order_no"],
        )

    def step(self) -> None:
        raise NotImplementedError

    def snapshot(self) -> dict:
        raise NotImplementedError

    def kpis(self) -> dict:
        raise NotImplementedError

    def save_results(self, result_path: str) -> None:
        raise NotImplementedError