from pathlib import Path
from tinydb import TinyDB
from production_line import ProductionLine


class PharmaLine(ProductionLine):
    STATION_TYPES = {
           "press",
           "metaldetector",
           "blister", 
           "checkweighter",
           "labeler",
           "palletizer"
    }
   
    VALID_STATES = {
           "WAITING",
           "PROCESSING",
           "CLEANING",
           "BLOCKED",
    }
   
    ALLOWED_TRANSITIONS = {
           "WAITING": {"CLEANING", "PROCESSING"},
           "CLEANING": {"PROCESSING"},
           "PROCESSING": {"WAITING", "BLOCKED"},
           "BLOCKED": {"WAITING"}
    }
   
    REQUIRED_STATION_FIELDS = (
           "station_id",
           "position",
           "type",
           "processing_time",
           "cleaning_time",
    )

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

        self.units = {}

        self.finished_goods_store: dict = {"count": 0, "per_order": {}}

        self.units_started: int = 0
        self.raw_material_withdrawn: int = 0

        self._station_work_ticks: dict[str, int] = {}
        self._any_cleaning_ticks: int = 0

    @staticmethod
    def _is_int(value: object) -> bool:
        return isinstance(value, int) and not isinstance(value, bool)


    def _set_state(self, station: dict, new_state: str) -> None:
        old_state = station["state"]
        if new_state not in self.ALLOWED_TRANSITIONS.get(old_state, set()):
            raise ValueError(f"Ungültiger Zustandsübergang bei f"{station['station_id']}: {old_state} -> {new_state}")

        station["state"] = new_state
    
   # Konfigurationsvalidierung    
    def _validate_config(
        self,
        config_rows: list[dict],
        station_rows: list[dict],
        product_rows: list[dict],
        batch_rows: list[dict],
        order_rows: list[dict],
    ) -> str:
        if not config_rows:
            raise ValueError("Ungültige Konfiguration: Tabelle 'config' ist leer.")

        team_number = str(config_rows[0].get("team_number", "")).strip()
        if not team_number:
            raise ValueError("Ungültige Konfiguration: 'team_number' fehlt oder ist leer.")

        if not station_rows:
            raise ValueError("Keine Stationen vorhanden.")
        
        if not product_rows:
            raise ValueError("Keine Produkte vorhanden.")

        # Stationen überprüfen
        seen_station_ids = set()
        station_types = set()
        seen_positions = set()

        for station in station_rows:
            for field in self.REQUIRED_STATION_FIELDS:
                if field not in station or station[field] is None:
                    raise ValueError(f"Pflichtfeld '{field}' fehlt: {station}")
                
            station_id = str(station["station_id"]).strip()
        
            if not station_id:
                raise ValueError(f"Ungültige station_id in Station: {station}")
            
            if station_id in seen_station_ids:
                raise ValueError(f"Doppelte station_id: {station_id}")
            
            seen_station_ids.add(station_id)

            if station_type not in self.STATION_TYPES:
                raise ValueError(f"Ungültiger Stationstyp bei Station {station_id}: {station_type}")

            if station_type in station_types:
                raise ValueError(f"Doppelte Station vom Typ '{station_type}' gefunden.")

            station_types.add(station_type)
            position = station["position"]

            # None bedeutet: Position ist nicht verbaut
            if position is None:
                continue 
            
            if not self._is_int(position) or position < 1:
                raise ValueError(f"Ungültige Position bei Station {station_id}: {position}")
            
            if position in seen_positions:
                raise ValueError(f"Doppelte Stationsposition: {position}")

            seen_positions.add(position)


            # Bearbeitungszeit überprüfen
            proc_time = station["processing_time"]
            if (not self._is_int(proc_time) or proc_time < 1):
                raise ValueError(f"Ungültige processing_time bei Station {station_id}: {proc_time}")

            # Reinigungszeit überprüfen
            clean_time = station["cleaning_time"]
            if not self._is_int(clean_time) or clean_time < 0:
                raise ValueError(f"Ungültige cleaning_time bei Station {station_id}: {clean_time}")


            # Pufferkapazität überprüfen
            capacity = station.get("buffer_capacity")

            if station_type == "press":
                if capacity is not None:
                    raise ValueError(f"Station {station_id} vom Typ 'press' darf keine buffer_capacity haben.")

            elif capacity is not None and (not self._is_int(capacity) or capacity < 0):
                raise ValueError(f"Ungültige buffer_capacity bei Station {station_id}")

            if len(seen_positions) < 2:
                raise ValueError("Die Produktionslinie benötigt mindestens 2 Stationen.")

            # Positionen müssen aufeinanderfolgend sein
            expected_positions = set(range(1, len(seen_positions) + 1))
            if set(seen_positions) != expected_positions:
                raise ValueError(f"Stationspositionen müssen aufeinanderfolgend sein. ")

            if station_type == "press" and position != 1:
                raise ValueError(f"Position 1 muss eine Presse sein.")    

            if station_type == "palletizer" and position != len(seen_positions):
                raise ValueError(f"Die letzte Position muss ein Palettierer sein.")

            # jede Station außer der Presse muss einen Puffer haben
            if station_type != "press" and capacity is None:
                raise ValueError(f"Station {station_id} vom Typ '{station_type}' muss eine buffer_capacity haben.")

            station_type = str(station["type"]).strip()
            if not station_type:
                raise ValueError(f"Ungültiger Stationstyp bei Station {station_id}")



        # Produkte überprüfen
        product_ids = set()
        for product in product_rows:

            product_id = str(product.get("product_id", "")).strip()
            material_id = str(product.get("material_id", "")).strip()

            if not product_id or not material_id:
                raise ValueError(f"ungültige Produktdaten: {product}")

            if product_id in product_ids:
                raise ValueError(f"Doppelte product_id: {product_id}")
            
            product_ids.add(product_id)


        # Rohstoffchargen überprüfen
        seen_batches = set()

        for batch in batch_rows:
            batch_no = str(batch.get("batch_no", "")).strip()
            
            if not batch_no:
                raise ValueError(f"Charge ohne gültige batch_no: {batch}")
            
            if batch_no in seen_batches:
                raise ValueError(f"Doppelte batch_no: {batch_no}")
            
            seen_batches.add(batch_no)

            quantity = batch.get("quantity", 0)
            if not self._is_int(quantity) or quantity < 0:
                raise ValueError(f"Ungültige quantity bei Charge {batch_no}: {quantity}")

            expiry_tick = batch.get("expiry_tick", 0)
            if not self._is_int(expiry_tick):
                raise ValueError(f"Ungültiger expiry_tick bei Charge {batch_no}: {expiry_tick}")

            material_id = batch.get("material_id", "")
            if not material_id:
                raise ValueError(f"Charge {batch_no} hat kein gültiges Material.")

        # Aufträge überprüfen
        seen_orders = set()
        for order in order_rows:
            order_no = order.get("order_no")

            if order_no is None or order_no in seen_orders:
                raise ValueError(f"Fehlende oder doppelte order_no: {order}")
            
            seen_orders.add(order_no)

            product_id = str(order.get("product_id", "")).strip()
            if product_id not in product_ids:
                raise ValueError(f"Auftrag {order_no} referenziert unbekanntes Produkt '{product_id}'.")


            quantity = order.get("quantity", 0)

            if not self._is_int(quantity) or quantity <= 0:
                raise ValueError(
                    f"Ungültige quantity bei Auftrag {order_no}: {quantity}"
                )

            arrival_tick = order.get("arrival_tick", 0)
            due_tick = order.get("due_tick", 0)

            if not self._is_int(arrival_tick) or not self._is_int(due_tick):
                raise ValueError(f"Ungültige Ticks bei Auftrag {order_no}.")
            
            if due_tick < arrival_tick:
                raise ValueError(f"due_tick ({due_tick}) < arrival_tick ({arrival_tick}) bei Auftrag {order_no}.")

        return team_number



    def load(self, db_path: str) -> None:
        path = Path(db_path)
        if not path.exists():
            raise FileNotFoundError(f"Datenbank nicht gefunden: {db_path}")

        db = TinyDB(path)
        try:
            config_rows = db.table("config").all()
            station_rows = db.table("stations").all()
            product_rows = db.table("products").all()
            batch_rows = db.table("raw_batches").all()
            order_rows = db.table("orders").all()
        finally:
            db.close()

        team_number = self._validate_config(
            config_rows=config_rows,
            station_rows=station_rows,
            product_rows=product_rows,
            batch_rows=batch_rows,
            order_rows=order_rows,
        )

        self._reset_state()
        self.team_number = team_number

        self._initialize_stations(station_rows)
        self._initialize_buffers()

        self.products = {
            str(p["product_id"]).strip(): dict(p) for p in product_rows
        }
        self.raw_material_store = sorted(
            [
                {
                    "batch_no": str(b["batch_no"]).strip(),
                    "material_id": str(b.get("material_id", "")).strip(),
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
                    "product_id": str(o["product_id"]).strip(),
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


    # Erstellt alle verbauten Stationen in Positionsreihenfolge
    def _initialize_stations(self):
        installed_rows = [
            station for station in station_rows
            if station.get("position") is not None
        ]
        installed_rows.sort(key=lambda station: station["position"])

        self.staitons[]
        self._station_work_ticks = {}

        for row in installed_rows:
            station_id = str(row["station_id"]).strip()
            self.stations.append = [{
                "station_id": station_id,
                "position": row["position"],
                "type": str(row["type"]).strip(),
                "processing_time": row["processing_time"],
                "cleaning_time": row["cleaning_time"],
                "buffer_capacity": row.get("buffer_capacity"),
                "state": "WAITING",
                "unit_id": None,
                "order_no": None,
                "product_id": None,
                "remaining_time": 0,
                "_last_product_id": None,
                "_worked_this_tick": False,
            }]

            self._station_work_ticks[station_id] = 0

    # erstellt für jede Station, außer der Presse, einen eigenenen Puffer
    def _initialize_buffers(self):
        self.buffers = {}

        for station in self.stations:
            if station["type"] == "press":
                continuew

            station_id =  station["station_id"]
            self.buffers[station_id] = {
                "capacity": station["buffer_capacity"],
                "unit_ids": []
            }


    def step(self) -> None:
        raise NotImplementedError

    def snapshot(self) -> dict:
        raise NotImplementedError

    def kpis(self) -> dict:
        raise NotImplementedError

    def save_results(self, result_path: str) -> None:
        raise NotImplementedError