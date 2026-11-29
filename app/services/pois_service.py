"""Serviço de POIs: junta o Qdrant (semelhança) e o MySQL (dados do POI).

O frontend só chama funções deste serviço; nunca fala diretamente com as bases.
Se o MySQL não estiver acessível, a app continua a funcionar só com o Qdrant.
"""

import json
from functools import lru_cache
from pathlib import Path

import mysql.connector

from app.repositories.mysql.mysql_repository import MySQLRepository
from app.services.semantic_search import semantic_search

DATASET_FILE = Path(__file__).resolve().parents[2] / "data" / "pois.json"


@lru_cache(maxsize=1)
def _repo_mysql() -> MySQLRepository:
    """Abre a ligação ao MySQL uma só vez."""
    return MySQLRepository()


def get_mysql() -> MySQLRepository | None:
    """Devolve a ligação ao MySQL, ou None se o MySQL não estiver acessível."""
    try:
        repo = _repo_mysql()
        repo.conn.ping(reconnect=True, attempts=2, delay=1)
        return repo
    except mysql.connector.Error as erro:
        print("Aviso: MySQL indisponível:", erro)
        return None


def listar_filtros() -> tuple[list[str], list[str]]:
    """Cidades e categorias para os filtros (do MySQL; se falhar, do dataset)."""
    mysql_repo = get_mysql()
    if mysql_repo:
        cidades = [d["nome"] for d in mysql_repo.listar_destinos()]
        categorias = [c["nome"] for c in mysql_repo.listar_categorias()]
        return cidades, categorias

    with open(DATASET_FILE, encoding="utf-8") as f:
        pois = json.load(f)
    return sorted({p["cidade"] for p in pois}), sorted({p["categoria"] for p in pois})


def pesquisar_pois(
    texto: str,
    limit: int = 5,
    cidade: str | None = None,
    categoria: str | None = None,
) -> list[dict]:
    """
    1) Qdrant: ids dos POIs mais parecidos com o texto (por ordem de semelhança);
    2) MySQL: dados desses POIs.
    Se um POI não existir no MySQL (ou o MySQL falhar), usa o payload do Qdrant.
    """
    resultados = semantic_search(texto, limit=limit, cidade=cidade, categoria=categoria)
    ids = [r["id"] for r in resultados]

    mysql_repo = get_mysql()
    detalhes = {p["id"]: p for p in mysql_repo.obter_pois_por_ids(ids)} if mysql_repo else {}

    pois = []
    for r in resultados:
        d = detalhes.get(r["id"])
        if d:
            pois.append({**d, "cidade": d["destino"], "score": r["score"], "origem": "mysql"})
        else:
            pois.append({**r, "morada": None, "descricao": None, "preco_medio": None,
                         "origem": "qdrant"})
    return pois


if __name__ == "__main__":
    import time

    print("Filtros:", listar_filtros())
    testes = [("jantar de peixe", "Lisboa"), ("museu de arte moderna", None),
              ("praia para fazer surf", None)]
    for texto, cidade in testes:
        inicio = time.perf_counter()
        pois = pesquisar_pois(texto, cidade=cidade)
        ms = (time.perf_counter() - inicio) * 1000
        print(f"\n'{texto}' ({cidade or 'todas'}) - {ms:.0f} ms")
        for p in pois:
            print(f"  [{p['origem']}] {p['id']} {p['nome']} | {p['cidade']} | "
                  f"{p['morada']} | {p['preco_medio']}")