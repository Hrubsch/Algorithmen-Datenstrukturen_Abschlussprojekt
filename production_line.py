from abc import ABC, abstractmethod


class ProductionLine(ABC):

    @abstractmethod
    def load(self, db_path: str) -> None:
        """Liest die Stammdaten aus der TinyDB-Datei, prüft die Konfiguration
        und setzt die Simulation auf Takt 0 zurück."""

    @abstractmethod
    def step(self) -> None:
        """Simuliert genau einen Takt."""

    @abstractmethod
    def snapshot(self) -> dict:
        """Liefert den aktuellen Zustand als dict."""

    @abstractmethod
    def kpis(self) -> dict:
        """Liefert die Kennzahlen des bisherigen Laufs."""

    @abstractmethod
    def save_results(self, result_path: str) -> None:
        """Speichert das Ergebnis des bisherigen Laufs in einer eigenen TinyDB-Datei."""