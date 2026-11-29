"""Serviço de POIs: junta o Qdrant (semelhança) e o MySQL (dados do POI).

O frontend só chama funções deste serviço; nunca fala diretamente com as bases.
Se o MySQL não estiver acessível, a app continua a funcionar só com o Qdrant.
"""

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

import mysql.connector

from app.repositories.mysql.mysql_repository import MySQLRepository
from app.repositories.vector.qdrant_repository import get_client, get_poi
from app.services.localizacao_service import ids_com_localizacao
from app.services.recommendations import similar_pois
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


def _juntar_detalhes(resultados: list[dict]) -> list[dict]:
    """Recebe resultados do Qdrant (ids + score) e junta-lhes os dados do MySQL."""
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


# ---------- NOVO: perceber cidade e categoria escritas no texto ----------

# Palavras (sem acentos, minúsculas) que indicam cada categoria
SINONIMOS_CATEGORIA = {
    "restaurante": {"restaurante", "restaurantes", "jantar", "jantares", "almoco", "almocar",
                    "comer", "refeicao", "peixe", "marisco", "marisqueira", "carne",
                    "petiscos", "tasca", "taberna"},
    "café": {"cafe", "cafes", "pastelaria", "bolos", "lanche", "pequeno"},
    "bar": {"bar", "bares", "cocktail", "cocktails", "cerveja", "copos", "noturna"},
    "museu": {"museu", "museus", "exposicao", "exposicoes"},
    "praia": {"praia", "praias", "banhos", "areal"},
    "miradouro": {"miradouro", "miradouros"},
    "igreja": {"igreja", "igrejas", "capela", "catedral"},
    "monumento": {"monumento", "monumentos", "castelo", "palacio", "torre"},
    "parque": {"parque", "parques", "jardim", "jardins", "piquenique"},
    "mercado": {"mercado", "mercados", "feira"},
    "atividade": {"atividade", "atividades", "aula", "aulas", "tour", "caminhada"},
}


def _sem_acentos(texto: str) -> str:
    """'Évora' -> 'evora' (para comparar sem ligar a acentos nem maiúsculas)."""
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()


# Localidades que não são cidades do dataset, mas ficam perto de uma delas
# (escritas sem acentos e em minúsculas). Ex.: "praia em Matosinhos" -> cidade Porto.
LOCALIDADES = {
    "matosinhos": "Porto", "vila nova de gaia": "Porto", "gaia": "Porto",
    "foz do douro": "Porto", "foz": "Porto", "leca da palmeira": "Porto",
    "belem": "Lisboa", "cascais": "Lisboa", "estoril": "Lisboa", "carcavelos": "Lisboa",
    "oeiras": "Lisboa", "costa da caparica": "Lisboa", "caparica": "Lisboa",
    "colares": "Sintra", "cabo da roca": "Sintra",
    "ilhavo": "Aveiro", "costa nova": "Aveiro", "gafanha": "Aveiro", "sao jacinto": "Aveiro",
    "olhao": "Faro", "ria formosa": "Faro",
    "praia da luz": "Lagos", "burgau": "Lagos", "sagres": "Lagos",
    "darque": "Viana do Castelo", "afife": "Viana do Castelo",
    "sameiro": "Braga", "bom jesus do monte": "Braga",
    "briteiros": "Guimarães", "penha": "Guimarães",
    "condeixa": "Coimbra", "conimbriga": "Coimbra",
}


def interpretar_pesquisa(texto: str, cidades: list[str]) -> tuple[str, str | None, str | None]:
    """
    Pesquisa híbrida (regras + vetores): deteta no texto uma cidade e uma categoria.
    Devolve (texto para o vetor, cidade detetada, categoria detetada).
    - Cidade do dataset (ex.: "no Porto"): sai do texto, porque passa a ser um filtro.
    - Localidade perto de uma cidade (ex.: "em Matosinhos"): filtra pela cidade (Porto)
      e o nome fica no texto, para o vetor preferir os sítios dessa localidade.
    - A categoria só é usada se houver uma única categoria detetada (sem ambiguidade).
    """
    cidade = None
    for c in cidades:
        padrao = rf"\b(?:em|no|na|de|do|da|perto de)?\s*(?:{re.escape(c)}|{re.escape(_sem_acentos(c))})\b"
        if re.search(padrao, texto, flags=re.IGNORECASE):
            cidade = c
            texto = re.sub(padrao, " ", texto, flags=re.IGNORECASE)
            texto = " ".join(texto.split())
            break

    if cidade is None:
        texto_simples = _sem_acentos(texto)
        for localidade, cidade_proxima in LOCALIDADES.items():
            if re.search(rf"\b{re.escape(localidade)}\b", texto_simples) and cidade_proxima in cidades:
                cidade = cidade_proxima
                break

    palavras = set(re.findall(r"[a-z]+", _sem_acentos(texto)))
    encontradas = [cat for cat, sinonimos in SINONIMOS_CATEGORIA.items() if palavras & sinonimos]
    categoria = encontradas[0] if len(encontradas) == 1 else None

    return texto, cidade, categoria


def pesquisar_pois(
    texto: str,
    limit: int = 5,
    cidade: str | None = None,
    categoria: str | None = None,
) -> list[dict]:
    """Pesquisa semântica (Qdrant) com os dados de cada POI (MySQL)."""
    resultados = semantic_search(texto, limit=limit, cidade=cidade, categoria=categoria)
    return _juntar_detalhes(resultados)


def obter_poi(poi_id: int) -> dict | None:
    """Dados de um POI: do MySQL; se não existir lá, do payload do Qdrant."""
    mysql_repo = get_mysql()
    if mysql_repo:
        d = mysql_repo.obter_poi(poi_id)
        if d:
            return {**d, "cidade": d["destino"], "origem": "mysql"}

    p = get_poi(get_client(), poi_id)
    if p:
        return {**p, "morada": None, "descricao": None, "preco_medio": None, "origem": "qdrant"}
    return None

def todos_os_pois() -> list[dict]:
    """Todos os POIs com localização, com os dados do MySQL (para a página Mapa).
    Se o MySQL não estiver acessível, usa os dados do dataset (data/pois.json)."""
    ids = ids_com_localizacao()
    mysql_repo = get_mysql()
    if mysql_repo:
        pois = [{**d, "cidade": d["destino"], "origem": "mysql"}
                for d in mysql_repo.obter_pois_por_ids(ids)]
        if pois:
            return pois

    com_localizacao = set(ids)
    with open(DATASET_FILE, encoding="utf-8") as f:
        return [{**p, "origem": "dataset"} for p in json.load(f) if p["id"] in com_localizacao]
    
def semelhantes(poi_id: int, cidade: str, limit: int = 4) -> tuple[list[dict], list[dict]]:
    """Os 2 blocos da página do POI: semelhantes nesta cidade e noutros destinos."""
    nesta_cidade = similar_pois(poi_id, limit=limit, cidade=cidade)
    outros_destinos = similar_pois(poi_id, limit=limit, excluir_cidade=cidade)
    return _juntar_detalhes(nesta_cidade), _juntar_detalhes(outros_destinos)


if __name__ == "__main__":
    cidades, _ = listar_filtros()
    for frase in ["jantar de peixe em Lisboa", "museu de arte em evora",
                  "praia para fazer surf", "aula de surf na praia em Lagos",
                  "sítio tranquilo para ver o pôr do sol"]:
        print(f"{frase!r:45} -> {interpretar_pesquisa(frase, cidades)}")