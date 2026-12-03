"""Compteur partagé par tous les visiteurs, remis à zéro chaque jour."""

import threading
from datetime import date


class DailyQuota:
    def __init__(self, limit: int):
        self.limit = limit
        self._lock = threading.Lock()
        self._day, self._count = date.today(), 0

    def take(self) -> bool:
        """Réserve une utilisation. Faux si la limite du jour est atteinte."""
        with self._lock:
            if self._day != date.today():
                self._day, self._count = date.today(), 0
            if self._count >= self.limit:
                return False
            self._count += 1
            return True
