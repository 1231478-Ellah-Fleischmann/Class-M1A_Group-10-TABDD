"""Locais perto de um ponto: consulta geográfica no MongoDB.

Usa find_pois_nearby (operador $near sobre o índice 2dsphere da coleção pois),
que devolve os POIs do mais perto para o mais longe. Os dados de cada POI
(nome, categoria, morada, preço) vêm depois do MySQL, pelo id comum.
"""

from math import asin, cos, radians, sin, sqrt

from pymongo.errors import PyMongoError

from app.services.historico_service import get_mongo
from app.services.pois_service import get_mysql


def distancia_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distância em linha reta entre dois pontos, em metros (fórmula de Haversine).
    Só serve para mostrar ao utilizador; quem filtra e ordena é o MongoDB."""
    dlat, dlon = radians(lat2 - lat1), radians(lon2 - lon1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2
    return 2 * 6_371_000 * asin(sqrt(a))


def pois_perto(lat: float, lon: float, raio_m: int = 2000, limite: int = 6,
               excluir_id: int | None = None) -> tuple[list[dict], bool]:
    """POIs a menos de raio_m metros do ponto, do mais perto para o mais longe.
    Devolve (pois, True), ou ([], False) se o MongoDB não estiver disponível."""
    mongo = get_mongo()
    if not mongo:
        return [], False
    try:
        # +1 porque o próprio POI (distância 0) também aparece no resultado
        docs = mongo.find_pois_nearby(lon, lat, max_distance_m=raio_m, limit=limite + 1)
    except PyMongoError as erro:
        print("Aviso: não foi possível procurar locais perto no MongoDB:", erro)
        return [], False
    docs = [d for d in docs if d["poi_id"] != excluir_id][:limite]

    mysql_repo = get_mysql()
    if not mysql_repo or not docs:
        return [], True
    detalhes = {p["id"]: p for p in mysql_repo.obter_pois_por_ids([d["poi_id"] for d in docs])}

    resultado = []
    for d in docs:                      # mantém a ordem do MongoDB (mais perto primeiro)
        p = detalhes.get(d["poi_id"])
        if not p:
            continue
        lon_p, lat_p = d["location"]["coordinates"]    # GeoJSON: [longitude, latitude]
        resultado.append({**p, "cidade": p["destino"], "origem": "mysql",
                          "lat": lat_p, "lon": lon_p,
                          "distancia_m": distancia_m(lat, lon, lat_p, lon_p)})
    return resultado, True