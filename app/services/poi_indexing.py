import json
import sys
from pathlib import Path

from app.repositories.vector.qdrant_repository import (
    VECTOR_COLLECTION,
    count_points,
    create_collection,
    delete_pois,
    get_client,
    get_poi,
    upsert_pois,
)
from app.services.embeddings import embed_documents, get_dimension

SAMPLE_FILE = Path("data/sample/pois_exemplo.json")
DATASET_FILE = Path("data/pois.json")


def load_pois(path: Path) -> list[dict]:
    """Lê uma lista de POIs de um ficheiro JSON."""
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def build_text(poi: dict, modo: str = "descricao") -> str:
    """Constrói o texto que vai ser transformado em vetor."""
    if modo == "descricao":
        return poi["descricao"]
    if modo == "enriquecido":
        return (
            f"{poi['nome']}. Categoria: {poi['categoria']}. "
            f"Cidade: {poi['cidade']}. {poi['descricao']}"
        )
    raise ValueError(f"Modo de texto desconhecido: {modo}")


def index_pois(
    pois: list[dict],
    collection_name: str = VECTOR_COLLECTION,
    modo_texto: str = "enriquecido",
    recreate: bool = False,
) -> int:
    """Gera os embeddings dos POIs e guarda-os no Qdrant."""
    client = get_client()
    create_collection(
        client,
        vector_size=get_dimension(),
        collection_name=collection_name,
        recreate=recreate,
    )

    textos = [build_text(poi, modo_texto) for poi in pois]
    vectors = embed_documents(textos)

    return upsert_pois(client, pois, vectors, collection_name=collection_name)


# ---------- NOVO: sincronizar um POI de cada vez ----------

def sync_poi(
    poi: dict,
    modo_texto: str = "enriquecido",
    collection_name: str = VECTOR_COLLECTION,
) -> None:
    """Cria ou atualiza um POI no Qdrant, depois de ter sido criado/alterado no MySQL."""
    vetor = embed_documents([build_text(poi, modo_texto)])[0]
    upsert_pois(get_client(), [poi], [vetor], collection_name=collection_name)


def remove_poi(poi_id: int, collection_name: str = VECTOR_COLLECTION) -> None:
    """Apaga um POI do Qdrant, depois de ter sido apagado no MySQL."""
    delete_pois(get_client(), [poi_id], collection_name=collection_name)


def teste_sync() -> None:
    """Testa criar, alterar e apagar um POI fictício (id 999999) na coleção."""
    from app.services.semantic_search import semantic_search

    client = get_client()
    print("Antes:", count_points(client), "pontos")

    poi = {
        "id": 999999,
        "nome": "POI de teste",
        "cidade": "Porto",
        "categoria": "museu",
        "descricao": "Museu de teste sobre azulejos e cerâmica portuguesa.",
    }
    sync_poi(poi)
    print("1. Criado:", get_poi(client, 999999), "| total:", count_points(client))

    poi["nome"] = "POI de teste (alterado)"
    poi["categoria"] = "bar"
    poi["descricao"] = "Bar de teste com música ao vivo e cocktails até de madrugada."
    sync_poi(poi)
    print("2. Alterado:", get_poi(client, 999999), "| total:", count_points(client))
    resultados = semantic_search("bar com música ao vivo", cidade="Porto", categoria="bar")
    print("   Pesquisa (bar, Porto):", [r["nome"] for r in resultados])

    remove_poi(999999)
    print("3. Apagado:", get_poi(client, 999999), "| total:", count_points(client))


if __name__ == "__main__":
    if "--teste-sync" in sys.argv:
        teste_sync()
        sys.exit()

    recriar = "--recriar" in sys.argv

    if "--maior" in sys.argv:
        ficheiro = Path("data/sample/pois_teste_modelos.json")  # 80 POIs de teste
    elif "--exemplo" in sys.argv:
        ficheiro = SAMPLE_FILE  # 8 POIs
    else:
        ficheiro = DATASET_FILE  # dataset final (585 POIs)
    pois = load_pois(ficheiro)
    print(f"{len(pois)} POIs lidos de {ficheiro}")

    inseridos = index_pois(pois, recreate=recriar)
    print(f"{inseridos} pontos inseridos/atualizados")
    print("Total de pontos na coleção:", count_points(get_client()))