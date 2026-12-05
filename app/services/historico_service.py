"""Histórico do utilizador: o que fez na app.

- Favoritos guardados: MySQL (favorito.data_adicionado). Funciona já.
- Visitas aos POIs: MongoDB (coleção user_interactions da Francisca, evento "view"
  com context.poi_id). Só quando o MONGODB_URI estiver preenchido no .env.
Sem MongoDB, a app mostra só os favoritos e não dá erro.
"""

import os
from functools import lru_cache
from datetime import datetime, timezone

from pymongo.errors import PyMongoError

from app.repositories.nosql.mongodb_repository import MongoDBRepository
from app.services.pois_service import get_mysql

# Sem isto, o pymongo espera 30 s antes de desistir se o MongoDB não responder.
TEMPO_LIMITE_MS = 3000


def _uri_com_tempo_limite(uri: str) -> str:
    """Acrescenta serverSelectionTimeoutMS às opções do URI."""
    if "?" in uri:
        return f"{uri}&serverSelectionTimeoutMS={TEMPO_LIMITE_MS}"
    resto = uri.split("://", 1)[-1]
    separador = "?" if "/" in resto else "/?"
    return f"{uri}{separador}serverSelectionTimeoutMS={TEMPO_LIMITE_MS}"


@lru_cache(maxsize=1)
def get_mongo() -> MongoDBRepository | None:
    """Ligação ao MongoDB (uma só vez), ou None se não estiver configurado ou acessível.
    Nota: o resultado fica guardado; se o MongoDB falhar, reinicia o Streamlit."""
    uri = os.getenv("MONGODB_URI")
    if not uri:
        print("Aviso: MONGODB_URI vazio; o histórico mostra só os favoritos.")
        return None
    try:
        repo = MongoDBRepository(uri=_uri_com_tempo_limite(uri))
        repo._client.admin.command("ping")  # confirma que o servidor responde
        return repo
    except PyMongoError as erro:
        print("Aviso: MongoDB indisponível:", erro)
        return None


def registar_visita(user_id: int, poi_id: int) -> None:
    """Guarda no MongoDB que o utilizador abriu a página de um POI (se houver MongoDB)."""
    mongo = get_mongo()
    if not mongo:
        return
    try:
        mongo.record_interaction(user_id, "view", {"poi_id": poi_id})
    except PyMongoError as erro:
        print("Aviso: não foi possível registar a visita:", erro)


def registar_pesquisa(user_id: int, texto: str, poi_ids: list[int],
                      cidade: str | None = None, categoria: str | None = None) -> None:
    """Guarda no MongoDB a pesquisa em linguagem natural (evento "search"), com o texto,
    os primeiros resultados e os filtros usados (se houver MongoDB)."""
    mongo = get_mongo()
    if not mongo:
        return
    filtros = {k: v for k, v in (("cidade", cidade), ("categoria", categoria)) if v}
    try:
        mongo.record_search(user_id, texto, result_poi_ids=poi_ids, filters=filtros or None)
    except PyMongoError as erro:
        print("Aviso: não foi possível registar a pesquisa:", erro)


def _sem_fuso(data: datetime) -> datetime:
    """O MongoDB devolve datas com fuso (UTC) e o MySQL sem fuso.
    Passa tudo a 'sem fuso' (em UTC) para se poderem ordenar juntas."""
    if data.tzinfo is not None:
        return data.astimezone(timezone.utc).replace(tzinfo=None)
    return data

def historico(user_id: int, limit: int = 30) -> tuple[list[dict], bool]:
    """Atividade mais recente primeiro: [{"tipo", "quando", "poi"}], ou, nas pesquisas,
    [{"tipo": "search", "quando", "query"}]. Devolve também se o MongoDB foi usado."""
    eventos = []

    mysql_repo = get_mysql()
    if mysql_repo:
        for linha in mysql_repo.listar_favoritos_com_data(user_id)[:limit]:
            eventos.append({"tipo": "favorito", "quando": linha["data_adicionado"],
                            "poi_id": linha["poi_id"]})

    mongo = get_mongo()
    if mongo:
        try:
            for e in mongo.get_recent_interactions(user_id, limit=limit):
                contexto = e.get("context") or {}
                poi_id = contexto.get("poi_id")
                if e["event_type"] == "search" and contexto.get("query"):
                    eventos.append({"tipo": "search", "quando": _sem_fuso(e["timestamp"]),
                                    "query": contexto["query"], "poi_id": None})
                elif poi_id is not None:
                    eventos.append({"tipo": e["event_type"], "quando": _sem_fuso(e["timestamp"]),
                                    "poi_id": int(poi_id)})
        except PyMongoError as erro:
            print("Aviso: não foi possível ler o histórico do MongoDB:", erro)

    # Datas todas sem fuso (ver _sem_fuso), para se poderem ordenar juntas.
    eventos.sort(key=lambda e: e["quando"], reverse=True)
    eventos = eventos[:limit]

    # Dados dos POIs (MySQL), uma só consulta para todos
    ids = list({e["poi_id"] for e in eventos if e["poi_id"] is not None})
    detalhes = ({p["id"]: {**p, "cidade": p["destino"], "origem": "mysql"}
                 for p in mysql_repo.obter_pois_por_ids(ids)} if mysql_repo and ids else {})
    resultado = []
    for e in eventos:
        if e["tipo"] == "search":
            resultado.append({"tipo": "search", "quando": e["quando"], "query": e["query"]})
        elif e["poi_id"] in detalhes:   # POIs apagados do MySQL são ignorados
            resultado.append({"tipo": e["tipo"], "quando": e["quando"],
                              "poi": detalhes[e["poi_id"]]})
    return resultado, mongo is not None