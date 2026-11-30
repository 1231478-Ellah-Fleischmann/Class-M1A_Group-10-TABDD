"""
Cenário NoSQL da análise de índices (Parte II-B).

Compara a mesma consulta com e sem índice usando explain("executionStats") e hint():
- hint("$natural") obriga a um COLLSCAN (sem índice), sem ter de apagar índices;
- hint(<nome do índice>) obriga a usar esse índice.
Cada medição é repetida N vezes e é usada a mediana (o Atlas partilhado tem ruído).

    python -m benchmarks.mongodb_indices --database smart_tourism_bench

Os dados são gerados com: python -m data.generate_mongo_data --database smart_tourism_bench
Os resultados são guardados em benchmarks/resultados/mongodb_<data>.md
"""

import argparse
import statistics
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from pymongo import ASCENDING, DESCENDING

from app.repositories.nosql.mongodb_repository import (
    IX_INTERACTIONS_TYPE_TS,
    IX_INTERACTIONS_USER_TS,
    MongoDBRepository,
)

RESULTS_DIR = Path(__file__).parent / "resultados"
NATURAL = [("$natural", 1)]  # hint para forçar COLLSCAN
IX_USER_ONLY = "bench_user_id_1"  # índice temporário só em user_id (sem o campo de ordenação)

lines: list[str] = []


def out(text: str = "") -> None:
    print(text)
    lines.append(text)


def plan_stages(plan: dict) -> str:
    """Resume a árvore do plano vencedor, ex.: LIMIT > FETCH > IXSCAN."""
    stages = []
    node = plan
    while node:
        stages.append(node.get("stage", "?"))
        node = node.get("inputStage") or (node.get("inputStages") or [None])[0]
    return " > ".join(stages)


def explain_find(coll, query, hint, sort=None, limit=0, projection=None, runs=5) -> dict:
    times = []
    for _ in range(runs):
        cursor = coll.find(query, projection).hint(hint)
        if sort:
            cursor = cursor.sort(sort)
        if limit:
            cursor = cursor.limit(limit)
        exp = cursor.explain()  # pymongo usa a verbosidade "allPlansExecution" ⊇ executionStats
        times.append(exp["executionStats"]["executionTimeMillis"])
    stats = exp["executionStats"]
    return {
        "plan": plan_stages(exp["queryPlanner"]["winningPlan"].get("queryPlan", exp["queryPlanner"]["winningPlan"])),
        "ms": statistics.median(times),
        "keys": stats["totalKeysExamined"],
        "docs": stats["totalDocsExamined"],
        "returned": stats["nReturned"],
    }


def wall_ms(fn, runs=5) -> float:
    times = []
    for _ in range(runs):
        start = time.perf_counter()
        fn()
        times.append((time.perf_counter() - start) * 1000)
    return statistics.median(times)


def table(rows: list[tuple[str, dict]]) -> None:
    out("| Variante | Plano | Tempo servidor (ms, mediana) | Chaves examinadas | Docs examinados | Docs devolvidos |")
    out("|---|---|---:|---:|---:|---:|")
    for label, r in rows:
        out(f"| {label} | `{r['plan']}` | {r['ms']:.0f} | {r['keys']:,} | {r['docs']:,} | {r['returned']:,} |")
    out()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--database", help="base de dados (por omissão MONGODB_DATABASE)")
    parser.add_argument("--runs", type=int, default=5)
    args = parser.parse_args()
    runs = args.runs

    with MongoDBRepository(database_name=args.database) as repo:
        coll = repo._interactions
        total = coll.count_documents({})
        version = repo._client.server_info()["version"]
        out(f"# Análise de índices: MongoDB ({date.today().isoformat()})")
        out()
        out(f"Base `{repo.db.name}`, MongoDB {version}, `user_interactions` com {total:,} documentos. "
            f"Mediana de {runs} execuções.")
        out()

        # utilizador muito ativo e utilizador típico (mediana)
        counts = list(coll.aggregate([
            {"$group": {"_id": "$user_id", "n": {"$sum": 1}}}, {"$sort": {"n": -1}},
        ]))
        heavy, typical = counts[0], counts[len(counts) // 2]
        out(f"Utilizador muito ativo: {heavy['_id']} ({heavy['n']:,} eventos); "
            f"utilizador típico (mediana): {typical['_id']} ({typical['n']:,} eventos).")
        out()

        # ---------------------------------------------------------------- C1
        out("## C1. Histórico recente de um utilizador (o índice ajuda)")
        out()
        out("```python\nfind({'user_id': U}).sort('timestamp', -1).limit(20)\n```")
        out()
        coll.create_index([("user_id", ASCENDING)], name=IX_USER_ONLY)
        try:
            for label, user in (("muito ativo", heavy), ("típico", typical)):
                q = {"user_id": user["_id"]}
                sort = [("timestamp", DESCENDING)]
                out(f"**Utilizador {label}** ({user['n']:,} eventos)")
                out()
                table([
                    ("sem índice (`$natural`)", explain_find(coll, q, NATURAL, sort, 20, runs=runs)),
                    ("índice só em `user_id`", explain_find(coll, q, IX_USER_ONLY, sort, 20, runs=runs)),
                    ("índice composto `(user_id, timestamp)`", explain_find(coll, q, IX_INTERACTIONS_USER_TS, sort, 20, runs=runs)),
                ])
        finally:
            coll.drop_index(IX_USER_ONLY)

        # ---------------------------------------------------------------- C2
        since = datetime.now(timezone.utc) - timedelta(days=7)
        q_recent = {"event_type": "view", "timestamp": {"$gte": since}}
        out("## C2. Visualizações dos últimos 7 dias, base dos POIs populares (o índice ajuda)")
        out()
        out("```python\nfind({'event_type': 'view', 'timestamp': {'$gte': agora - 7 dias}})\n```")
        out()
        table([
            ("sem índice (`$natural`)", explain_find(coll, q_recent, NATURAL, runs=runs)),
            ("índice `(event_type, timestamp)`", explain_find(coll, q_recent, IX_INTERACTIONS_TYPE_TS, runs=runs)),
        ])
        pipeline = [
            {"$match": q_recent},
            {"$group": {"_id": "$context.poi_id", "views": {"$sum": 1}}},
            {"$sort": {"views": -1}}, {"$limit": 10},
        ]
        t_nat = wall_ms(lambda: list(coll.aggregate(pipeline, hint={"$natural": 1})), runs)
        t_ix = wall_ms(lambda: list(coll.aggregate(pipeline, hint=IX_INTERACTIONS_TYPE_TS)), runs)
        out(f"Agregação completa (`most_viewed_pois`), tempo medido no cliente (inclui rede): "
            f"sem índice {t_nat:.0f} ms, com índice {t_ix:.0f} ms.")
        out()

        # ---------------------------------------------------------------- C3
        n_search = coll.count_documents({"event_type": "search"})
        out("## C3. Todas as pesquisas, filtro pouco seletivo (o índice não ajuda)")
        out()
        out("```python\nfind({'event_type': 'search'}, {'context.query': 1})\n```")
        out()
        out(f"Devolve {n_search:,} de {total:,} documentos ({n_search / total:.0%}).")
        out()
        q = {"event_type": "search"}
        proj = {"_id": 0, "context.query": 1}
        table([
            ("sem índice (`$natural`)", explain_find(coll, q, NATURAL, projection=proj, runs=runs)),
            ("índice `(event_type, timestamp)`", explain_find(coll, q, IX_INTERACTIONS_TYPE_TS, projection=proj, runs=runs)),
        ])
        winner = coll.find(q, proj).explain()["queryPlanner"]["winningPlan"]
        out(f"Sem `hint`, o otimizador escolhe: `{plan_stages(winner.get('queryPlan', winner))}`.")
        out()

        # ---------------------------------------------------------------- C4
        out("## C4. Custo dos índices: espaço e escrita")
        out()
        stats = repo.db.command("collStats", "user_interactions")
        out("| Índice | Tamanho (MB) |")
        out("|---|---:|")
        for name, size in stats["indexSizes"].items():
            out(f"| `{name}` | {size / 1e6:.1f} |")
        out(f"| **dados da collection** | {stats['size'] / 1e6:.1f} |")
        out()

        tmp_name = "bench_write_cost"
        sample = list(coll.find({}, {"_id": 0}).limit(5_000))
        results = {}
        for label, with_indexes in (("só `_id`", False), ("com os 3 índices secundários", True)):
            repo.db.drop_collection(tmp_name)
            tmp = repo.db[tmp_name]
            if with_indexes:
                tmp.create_index("event_id", unique=True)
                tmp.create_index([("user_id", 1), ("timestamp", -1)])
                tmp.create_index([("event_type", 1), ("timestamp", -1)])
            docs = [{**d, "event_id": str(uuid4())} for d in sample]
            start = time.perf_counter()
            for i in range(0, len(docs), 1_000):
                tmp.insert_many(docs[i:i + 1_000], ordered=False)
            results[label] = (time.perf_counter() - start) * 1000
        repo.db.drop_collection(tmp_name)
        out(f"Inserção de {len(sample):,} documentos em lotes de 1 000 (tempo no cliente, inclui rede):")
        out()
        for label, ms in results.items():
            out(f"- {label}: {ms:,.0f} ms")
        out()
        out("Nota: no Atlas o tempo de inserção medido no cliente é dominado pela latência de rede "
            "(cada lote é uma ida e volta ao servidor), pelo que a diferença entre as duas variantes "
            "fica dentro do ruído. O custo de escrita dos índices existe (cada inserção atualiza 4 "
            "árvores B em vez de 1), mas só se mede de forma fiável num servidor local.")
        out()

    RESULTS_DIR.mkdir(exist_ok=True)
    path = RESULTS_DIR / f"mongodb_{date.today().isoformat()}.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nResultados guardados em {path}")


if __name__ == "__main__":
    main()
