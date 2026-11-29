"""Localização dos POIs (latitude/longitude).

Fonte final: MongoDB (coleção da Francisca, GeoJSON + índice 2dsphere).
Por agora (plano B): data/pois.json. Quando o MongoDB estiver pronto, só muda a
função coordenadas(); o resto da app não precisa de saber de onde vêm.
"""

import json
from functools import lru_cache
from pathlib import Path

DATASET_FILE = Path(__file__).resolve().parents[2] / "data" / "pois.json"


@lru_cache(maxsize=1)
def _coordenadas_dataset() -> dict[int, tuple[float, float]]:
    """Lê as coordenadas do dataset uma só vez: {poi_id: (latitude, longitude)}."""
    with open(DATASET_FILE, encoding="utf-8") as f:
        return {p["id"]: (p["latitude"], p["longitude"]) for p in json.load(f)}

def ids_com_localizacao() -> list[int]:
    """Ids de todos os POIs que têm localização (para a página Mapa)."""
    return list(_coordenadas_dataset())

def coordenadas(ids: list[int]) -> dict[int, tuple[float, float]]:
    """{poi_id: (latitude, longitude)} dos POIs pedidos (os que não tiverem são ignorados)."""
    todas = _coordenadas_dataset()
    return {i: todas[i] for i in ids if i in todas}


def com_coordenadas(pois: list[dict]) -> list[dict]:
    """Acrescenta 'lat' e 'lon' a cada POI (os POIs sem coordenadas ficam de fora)."""
    coords = coordenadas([p["id"] for p in pois])
    return [{**p, "lat": coords[p["id"]][0], "lon": coords[p["id"]][1]}
            for p in pois if p["id"] in coords]