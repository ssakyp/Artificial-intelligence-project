from __future__ import annotations

import os
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

OSM_TILE_URL = "https://tile.openstreetmap.org/{zoom}/{x}/{y}.png"
USER_AGENT = "food-rescue-dispatch-visualizer/1.0"
REQUEST_TIMEOUT_SECONDS = 15
MAX_ZOOM = 18


class TileUnavailableError(RuntimeError):
    pass


@dataclass(frozen=True)
class TileCoordinate:
    zoom: int
    x: int
    y: int

    @classmethod
    def parse(cls, zoom: str, x: str, y: str) -> TileCoordinate:
        coordinate = cls(int(zoom), int(x), int(y))
        tile_count = 2**coordinate.zoom
        is_in_range = 0 <= coordinate.zoom <= MAX_ZOOM and 0 <= coordinate.x < tile_count and 0 <= coordinate.y < tile_count
        if not is_in_range:
            raise ValueError(f"Tile {zoom}/{x}/{y} is outside the map")
        return coordinate

    def to_url(self) -> str:
        return OSM_TILE_URL.format(zoom=self.zoom, x=self.x, y=self.y)


class TileCache:
    def __init__(self, cache_dir: Path) -> None:
        self._cache_dir = cache_dir
        self._write_lock = threading.Lock()

    def get_tile(self, coordinate: TileCoordinate) -> bytes:
        tile_path = self._build_tile_path(coordinate)
        if tile_path.exists():
            return tile_path.read_bytes()
        tile = self._download_tile(coordinate)
        self._save_tile(tile_path, tile)
        return tile

    def _build_tile_path(self, coordinate: TileCoordinate) -> Path:
        return self._cache_dir / str(coordinate.zoom) / str(coordinate.x) / f"{coordinate.y}.png"

    def _download_tile(self, coordinate: TileCoordinate) -> bytes:
        request = urllib.request.Request(coordinate.to_url(), headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
                return response.read()
        except (urllib.error.URLError, TimeoutError) as error:
            raise TileUnavailableError(f"Map tile request failed: {error}") from error

    def _save_tile(self, tile_path: Path, tile: bytes) -> None:
        with self._write_lock:
            tile_path.parent.mkdir(parents=True, exist_ok=True)
            partial_path = tile_path.with_suffix(".part")
            partial_path.write_bytes(tile)
            os.replace(partial_path, tile_path)
