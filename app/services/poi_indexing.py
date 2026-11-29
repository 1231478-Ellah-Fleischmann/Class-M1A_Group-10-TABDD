import json
from pathlib import Path

from app.repositories.vector.qdrant_repository import (
    VECTOR_COLLECTION, 
    count_points,
    create_collection,
    get_client,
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


if __name__ == "__main__":
    import sys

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