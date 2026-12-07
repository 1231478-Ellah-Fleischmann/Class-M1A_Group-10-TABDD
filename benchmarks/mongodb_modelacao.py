"""
Impacto da modelação no MongoDB: padrões Subset e Computed (só leituras).

Compara, para as duas leituras mais frequentes da página do POI e da página inicial,
ler o documento do POI (valores pré-calculados) com calcular tudo na leitura a partir
da collection reviews:

- M1. Página do POI: média, número de avaliações e 5 comentários mais recentes.
- M2. "Imperdíveis": os POIs com melhor média (com pelo menos 20 avaliações).

Não escreve nada na base. Mediana de N execuções; o tempo de cliente inclui a rede.

    python -m benchmarks.mongodb_modelacao
    python -m benchmarks.mongodb_modelacao --database smart_tourism --runs 15
"""

import argparse
import statistics
import time
from datetime import date
from pathlib import Path

from pymongo import DESCENDING

from app.repositories.nosql.mongodb_repository import WITH_TEXT, MongoDBRepository

RESULTS_DIR = Path(__file__).parent / "resultados"
MIN_AVALIACOES = 20

lines: list[str] = []


def out(text: str = "") -> None:
    print(text)
    lines.append(text)


def cliente_ms(fn, runs: int) -> float:
    fn()  # aquecimento (ligação e cache do servidor)
    tempos = []
    for _ in range(runs):
        inicio = time.perf_counter()
        fn()
        tempos.append((time.perf_counter() - inicio) * 1000)
    return statistics.median(tempos)


def find_stats(cursor) -> dict:
    s = cursor.explain()["executionStats"]
    return {"docs": s["totalDocsExamined"], "keys": s["totalKeysExamined"],
            "ms": s["executionTimeMillis"]}


def aggregate_stats(db, coll: str, pipeline: list) -> dict:
    """Docs e chaves examinados por uma agregação (soma das fases de leitura)."""
    exp = db.command("explain", {"aggregate": coll, "pipeline": pipeline, "cursor": {}},
                     verbosity="executionStats")
    stats = exp.get("executionStats") or exp["stages"][0]["$cursor"]["executionStats"]
    return {"docs": stats["totalDocsExamined"], "keys": stats["totalKeysExamined"],
            "ms": stats["executionTimeMillis"]}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--database", help="base de dados (por omissão MONGODB_DATABASE)")
    parser.add_argument("--runs", type=int, default=15)
    args = parser.parse_args()

    with MongoDBRepository(database_name=args.database, create_indexes=False) as repo:
        db, pois, reviews = repo.db, repo._pois, repo._reviews
        n_reviews, n_pois = reviews.estimated_document_count(), pois.estimated_document_count()

        # POI com mais avaliações (pior caso para calcular na leitura) e um POI mediano
        contagens = list(reviews.aggregate([
            {"$group": {"_id": "$poi_id", "n": {"$sum": 1}}}, {"$sort": {"n": -1}}]))
        maior, mediano = contagens[0], contagens[len(contagens) // 2]

        out(f"# Impacto da modelação: Subset e Computed ({date.today().isoformat()})")
        out()
        out(f"Base `{db.name}`: {n_pois} POIs, {n_reviews:,} avaliações. "
            f"Mediana de {args.runs} execuções (tempo no cliente inclui a rede até ao Atlas).")
        out()

        # ------------------------------------------------------------------ M1
        out("## M1. Página do POI: média, contagem e 5 comentários mais recentes")
        out()
        out("| POI | Variante | Operações | Docs examinados | Chaves examinadas | Tempo cliente (ms) |")
        out("|---|---|---:|---:|---:|---:|")
        for rotulo, alvo in (("com mais avaliações", maior), ("mediano", mediano)):
            pid = alvo["_id"]

            def modelado():
                return pois.find_one({"poi_id": pid}, {"_id": 0, "rating_summary": 1,
                                                       "review_count": 1, "recent_reviews": 1})

            media_pipeline = [{"$match": {"poi_id": pid, "rating": {"$type": "number"}}},
                              {"$group": {"_id": None, "avg": {"$avg": "$rating"},
                                          "n": {"$sum": 1}}}]

            def na_leitura():
                list(reviews.aggregate(media_pipeline))
                list(reviews.find({"poi_id": pid, **WITH_TEXT})
                     .sort("created_at", DESCENDING).limit(5))
                reviews.count_documents({"poi_id": pid, **WITH_TEXT})

            s1 = find_stats(pois.find({"poi_id": pid}).limit(1))
            a = aggregate_stats(db, "reviews", media_pipeline)
            b = find_stats(reviews.find({"poi_id": pid, **WITH_TEXT})
                           .sort("created_at", DESCENDING).limit(5))
            c = aggregate_stats(db, "reviews", [{"$match": {"poi_id": pid, **WITH_TEXT}},
                                                {"$count": "n"}])
            docs = a["docs"] + b["docs"] + c["docs"]
            keys = a["keys"] + b["keys"] + c["keys"]
            out(f"| {pid} ({rotulo}, {alvo['n']} avaliações) | documento do POI (Subset + Computed) "
                f"| 1 | {s1['docs']} | {s1['keys']} | {cliente_ms(modelado, args.runs):.0f} |")
            out(f"| | calcular a partir de `reviews` | 3 | {docs} | {keys} "
                f"| {cliente_ms(na_leitura, args.runs):.0f} |")
        out()

        # ------------------------------------------------------------------ M2
        out(f"## M2. \"Imperdíveis\": 20 POIs com melhor média (mínimo {MIN_AVALIACOES} avaliações)")
        out()
        top_pipeline = [
            {"$match": {"rating": {"$type": "number"}}},
            {"$group": {"_id": "$poi_id", "avg": {"$avg": "$rating"}, "n": {"$sum": 1}}},
            {"$match": {"n": {"$gte": MIN_AVALIACOES}}},
            {"$sort": {"avg": -1, "n": -1}}, {"$limit": 20},
        ]

        def top_modelado():
            return list(pois.find({"rating_summary.count": {"$gte": MIN_AVALIACOES}},
                                  {"_id": 0, "poi_id": 1, "rating_summary": 1})
                        .sort([("rating_summary.average", -1), ("rating_summary.count", -1)])
                        .limit(20))

        s = find_stats(pois.find({"rating_summary.count": {"$gte": MIN_AVALIACOES}})
                       .sort([("rating_summary.average", -1), ("rating_summary.count", -1)])
                       .limit(20))
        a = aggregate_stats(db, "reviews", top_pipeline)
        ids_modelado = [d["poi_id"] for d in top_modelado()]
        ids_leitura = [d["_id"] for d in reviews.aggregate(top_pipeline)]
        out("| Variante | Docs examinados | Tempo servidor (ms) | Tempo cliente (ms) |")
        out("|---|---:|---:|---:|")
        out(f"| `pois` ordenada por `rating_summary.average` (Computed) | {s['docs']} | {s['ms']} "
            f"| {cliente_ms(top_modelado, args.runs):.0f} |")
        out(f"| agregação `$group` sobre `reviews` | {a['docs']:,} | {a['ms']} "
            f"| {cliente_ms(lambda: list(reviews.aggregate(top_pipeline)), args.runs):.0f} |")
        out()
        iguais = len(set(ids_modelado) & set(ids_leitura))
        out(f"Os dois métodos devolvem {iguais} dos mesmos 20 POIs "
            "(diferenças só por empates e pelo arredondamento da média a 2 casas).")
        out()

    RESULTS_DIR.mkdir(exist_ok=True)
    caminho = RESULTS_DIR / f"mongodb_modelacao_{date.today().isoformat()}.md"
    caminho.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nResultados guardados em {caminho}")


if __name__ == "__main__":
    main()
