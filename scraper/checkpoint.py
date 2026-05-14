from __future__ import annotations

import json
from pathlib import Path
from typing import Set


class CheckpointStore:
    """Persists processed place ids to allow resumable scraping."""

    def __init__(self, path: str | Path = "checkpoint.json") -> None:
        self.path = Path(path)
        self._processed_place_ids: Set[str] = set()
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            self._processed_place_ids = set()
            return

        with self.path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)

        self._processed_place_ids = set(data.get("processed_place_ids", []))

    def save(self) -> None:
        payload = {
            "processed_place_ids": sorted(self._processed_place_ids),
            "count": len(self._processed_place_ids),
        }
        with self.path.open("w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)

    def has(self, place_id: str) -> bool:
        return place_id in self._processed_place_ids

    def add(self, place_id: str) -> None:
        self._processed_place_ids.add(place_id)

    def add_and_persist(self, place_id: str) -> None:
        self.add(place_id)
        self.save()

    @property
    def count(self) -> int:
        return len(self._processed_place_ids)
