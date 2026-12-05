"""
Gera dados sintéticos para o MongoDB (perfis, histórico de atividade e reviews).

    python -m data.generate_mongo_data --reset                       # valores por omissão
    python -m data.generate_mongo_data --reset --users 2000 --interactions 300000
    python -m data.generate_mongo_data --database smart_tourism_bench   # base separada (benchmarks)
    python -m data.generate_mongo_data --sync-pois                  # só sincroniza localizações e resumos

Decisões para os dados serem realistas (e úteis para a análise de índices):
- user_id de 1 a --users: têm de corresponder aos utilizador.id carregados no MySQL;
- poi_id e categorias vêm do ficheiro de POIs (os mesmos ids do MySQL/Qdrant);
- a atividade segue uma distribuição de cauda longa (poucos utilizadores muito ativos,
  muitos pouco ativos), como numa plataforma real;
- 70% das visualizações e pesquisas são de categorias dos interesses do perfil;
- datas distribuídas pelos últimos 365 dias.

Com --reset as collections são apagadas e recriadas (validadores + índices).
Os índices são criados DEPOIS da carga em massa: é mais rápido do que mantê-los a cada inserção.
"""

import argparse
import itertools
import json
import random
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID

from pymongo import UpdateOne

from app.repositories.nosql.mongodb_repository import MongoDBRepository

POIS_FILE = Path(__file__).parent / "pois.json"
LOCATION_FILE = Path(__file__).parent / "pois.json"
BATCH = 10_000

# distribuição dos tipos de evento (as reviews são geradas à parte)
EVENT_WEIGHTS = {"view": 0.55, "search": 0.35, "favorite_add": 0.04, "favorite_remove": 0.01, "rating": 0.05}

TRAVEL_STYLES = ["relaxed", "adventure", "cultural", "family", "romantic", "budget"]
BUDGETS = ["low", "medium", "high"]
ACTIVITIES = ["walking", "photography", "food", "history", "swimming", "hiking", "nightlife", "shopping"]

CATEGORY_PLURAL = {
    "museu": "museus", "monumento": "monumentos", "restaurante": "restaurantes tradicionais",
    "parque": "parques", "praia": "praias", "café": "cafés", "igreja": "igrejas",
    "atividade": "atividades ao ar livre", "miradouro": "miradouros", "mercado": "mercados", "bar": "bares",
}
SEARCH_TEMPLATES = [
    "{cat} em {city}", "{cat} para visitar em {city}", "melhores {cat} perto do centro de {city}",
    "{cat} calmos para famílias", "{cat} com vista", "{cat} baratos em {city}", "{cat}",
]
# Frases das reviews separadas pela nota, para o texto bater certo com as estrelas
TEXTOS_POR_NOTA = {
    5: ["Excelente! Voltarei com certeza.", "Superou as expectativas, recomendo a todos.",
        "Um dos melhores sítios que visitei em Portugal.", "Simplesmente fantástico."],
    4: ["Gostei muito, vale a pena a visita.", "Muito bom, só não dou 5 estrelas por causa das filas.",
        "Boa experiência, recomendo.", "Agradável e bem cuidado."],
    3: ["Razoável, nada de especial.", "Experiência agradável, mas estava cheio de gente.",
        "Bonito, mas um pouco caro para o que oferece.", "Esperava um pouco mais, mas não é mau."],
    2: ["Não correspondeu às expectativas.", "Mal organizado, não gostei muito.",
        "Muito caro para o que oferece.", "Fraco, não voltaria."],
    1: ["Péssima experiência, não recomendo.", "Uma desilusão completa.",
        "Perdemos o nosso tempo, evitem.", "Mau atendimento e espaço descuidado."],
}
# Frases de cada categoria: "bom" junta-se às notas 4-5, "mau" às notas 1-2 (a nota 3 leva uma das duas)
TEXTOS_POR_CATEGORIA = {
    "museu": {"bom": ["A coleção está muito bem organizada.", "Os textos explicativos são muito claros."],
              "mau": ["Metade das salas estava fechada.", "Pouca informação sobre as peças."]},
    "monumento": {"bom": ["A história do sítio é impressionante.", "Está muito bem conservado."],
                  "mau": ["Falta informação para os visitantes.", "Partes em obras e sem acesso."]},
    "restaurante": {"bom": ["O peixe estava ótimo e o serviço foi rápido.", "Comida caseira e doses generosas."],
                    "mau": ["A comida veio fria.", "Esperámos quase uma hora pelos pratos."]},
    "parque": {"bom": ["Ótimo para passear e fazer piqueniques.", "Muito verde e bem tratado."],
               "mau": ["Pouca sombra e caixotes do lixo cheios.", "Relva e caminhos mal cuidados."]},
    "praia": {"bom": ["Areia limpa e água transparente.", "Boa para ir com crianças, tem nadador-salvador."],
              "mau": ["Muito cheia e com lixo na areia.", "Difícil arranjar estacionamento."]},
    "café": {"bom": ["O café é ótimo e os pastéis também.", "Ambiente acolhedor para ler um livro."],
             "mau": ["Os bolos não estavam frescos.", "Serviço muito lento."]},
    "igreja": {"bom": ["O interior é lindíssimo.", "Um sítio calmo, com muita história."],
               "mau": ["Estava fechada no horário anunciado.", "Pouca informação sobre a igreja."]},
    "atividade": {"bom": ["Os guias foram simpáticos e profissionais.", "Uma experiência diferente e divertida."],
                  "mau": ["Mal organizado e começou muito atrasado.", "Caro para o tempo que dura."]},
    "miradouro": {"bom": ["A vista ao pôr do sol é fantástica.", "Ótimo para fotografias."],
                  "mau": ["Cheio de gente, mal se vê a paisagem.", "Difícil de lá chegar."]},
    "mercado": {"bom": ["Produtos frescos e bancas variadas.", "Bom sítio para provar produtos locais."],
                "mau": ["Muitas bancas fechadas.", "Preços pensados para turistas."]},
    "bar": {"bom": ["Bons cocktails e boa música.", "Ambiente animado e empregados simpáticos."],
            "mau": ["Bebidas caras e música demasiado alta.", "Serviço demorado."]},
}
REVIEW_TAGS = ["vista", "família", "caro", "barato", "cheio", "calmo", "acessível", "romântico"]


def load_pois() -> list[dict]:
    with open(POIS_FILE, encoding="utf-8") as f:
        return json.load(f)


def load_poi_locations() -> list[dict]:
    with open(LOCATION_FILE, encoding="utf-8") as f:
        return json.load(f)


def sync_poi_locations(repo: MongoDBRepository, pois: list[dict]) -> int:
    now = datetime.now(timezone.utc)
    updates = [
        UpdateOne(
            {"poi_id": poi["id"]},
            {
                "$set": {
                    "location": {
                        "type": "Point",
                        "coordinates": [float(poi["longitude"]), float(poi["latitude"])],
                    },
                    "updated_at": now,
                },
                "$setOnInsert": {
                    "poi_id": poi["id"],
                    "rating_summary": {"average": None, "count": 0, "sum": 0},
                    "review_count": 0,
                    "recent_reviews": [],
                },
            },
            upsert=True,
        )
        for poi in pois
    ]
    if updates:
        repo._pois.bulk_write(updates, ordered=False)
    return len(updates)


def make_profiles(n_users: int, categories: list[str], rnd: random.Random) -> list[dict]:
    now = datetime.now(timezone.utc)
    return [
        {
            "user_id": uid,
            "interests": rnd.sample(categories, rnd.randint(1, 3)),
            "travel_style": rnd.choice(TRAVEL_STYLES),
            "budget_level": rnd.choice(BUDGETS),
            "preferred_activities": rnd.sample(ACTIVITIES, rnd.randint(1, 3)),
            "created_at": now,
            "updated_at": now,
        }
        for uid in range(1, n_users + 1)
    ]


def make_interactions(
    n: int, profiles: list[dict], pois: list[dict], rnd: random.Random
):
    """Gera os eventos em lotes (para não ter tudo em memória)."""
    by_cat: dict[str, list[dict]] = {}
    for p in pois:
        by_cat.setdefault(p["categoria"], []).append(p)
    interests = {p["user_id"]: p["interests"] for p in profiles}
    user_ids = list(interests)
    # cauda longa: peso do utilizador de rank r = 1 / r^1.1 (ordem aleatória dos ranks)
    ranks = list(range(1, len(user_ids) + 1))
    rnd.shuffle(ranks)
    cum_weights = list(itertools.accumulate(1 / r**1.1 for r in ranks))
    types, type_w = zip(*EVENT_WEIGHTS.items())
    now = datetime.now(timezone.utc)
    year = 365 * 24 * 3600

    batch = []
    for _ in range(n):
        uid = rnd.choices(user_ids, cum_weights=cum_weights)[0]
        etype = rnd.choices(types, type_w)[0]
        cats = interests[uid] if rnd.random() < 0.7 else list(by_cat)
        poi = rnd.choice(by_cat[rnd.choice(cats)])
        if etype == "search":
            context = {
                "query": rnd.choice(SEARCH_TEMPLATES).format(
                    cat=CATEGORY_PLURAL.get(poi["categoria"], poi["categoria"]), city=poi["cidade"]
                ),
                "result_poi_ids": [poi["id"]] + rnd.sample([p["id"] for p in pois], 4),
            }
        elif etype == "view":
            context = {"poi_id": poi["id"], "source": rnd.choice(["search", "recommendation", "similar", "map"])}
        elif etype == "rating":
            context = {"poi_id": poi["id"], "value": rnd.randint(1, 5)}
        else:
            context = {"poi_id": poi["id"]}
        batch.append(
            {
                "event_id": str(UUID(int=rnd.getrandbits(128), version=4)),
                "user_id": uid,
                "event_type": etype,
                "context": context,
                "timestamp": now - timedelta(seconds=rnd.randint(0, year)),
            }
        )
        if len(batch) == BATCH:
            yield batch
            batch = []
    if batch:
        yield batch


def review_text(rating: int, category: str, rnd: random.Random) -> str:
    """Texto coerente com a nota: uma frase geral da nota + (muitas vezes) uma frase da categoria."""
    sentences = [rnd.choice(TEXTOS_POR_NOTA[rating])]
    by_type = TEXTOS_POR_CATEGORIA.get(category)
    if by_type and rnd.random() < 0.7:
        if rating >= 4:
            kind = "bom"
        elif rating <= 2:
            kind = "mau"
        else:
            kind = rnd.choice(["bom", "mau"])   # nota 3: às vezes uma coisa boa, às vezes uma má
        sentences.append(rnd.choice(by_type[kind]))
    return " ".join(sentences)


def make_reviews(n: int, n_users: int, pois: list[dict], rnd: random.Random):
    """Reviews com par (user_id, poi_id) único.
    Cada POI tem uma 'qualidade' (média esperada) e as notas variam à volta dela,
    para haver locais com média alta e outros com média baixa, como numa plataforma real."""
    now = datetime.now(timezone.utc)
    quality = {p["id"]: rnd.uniform(3.4, 4.9) for p in pois}   # como em sites reais: a maioria 4-5★
    category = {p["id"]: p["categoria"] for p in pois}
    pairs: set[tuple[int, int]] = set()
    n = min(n, n_users * len(pois))
    while len(pairs) < n:
        pairs.add((rnd.randint(1, n_users), rnd.choice(pois)["id"]))
    reviews = []
    for uid, pid in sorted(pairs):   # ordenado: com a mesma semente, os dados saem sempre iguais
        created = now - timedelta(seconds=rnd.randint(0, 365 * 24 * 3600))
        replies = [
            {"user_id": rnd.randint(1, n_users), "text": "Obrigado pela dica!", "created_at": created + timedelta(days=1)}
            for _ in range(rnd.choice([0, 0, 0, 1, 2]))
        ]
        rating = min(5, max(1, round(rnd.gauss(quality[pid], 0.8))))
        reviews.append(
            {
                "user_id": uid,
                "poi_id": pid,
                "rating": rating,
                "title": None,
                "text": review_text(rating, category[pid], rnd),
                "tags": rnd.sample(REVIEW_TAGS, rnd.randint(0, 2)),
                "language": "pt",
                "replies": replies,
                "reply_count": len(replies),
                "created_at": created,
                "updated_at": created,
            }
        )
    return reviews


def insert_batches(coll, batches, label: str) -> int:
    total = 0
    start = time.perf_counter()
    for batch in batches:
        coll.insert_many(batch, ordered=False)
        total += len(batch)
        print(f"  {label}: {total:,} documentos ({time.perf_counter() - start:.0f}s)", end="\r")
    print()
    return total


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--users", type=int, default=2_000)
    parser.add_argument("--interactions", type=int, default=300_000)
    parser.add_argument("--reviews", type=int, default=20_000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--database", help="base de dados de destino (por omissão MONGODB_DATABASE)")
    parser.add_argument("--reset", action="store_true", help="apaga e recria as collections antes de carregar")
    parser.add_argument(
        "--sync-pois",
        action="store_true",
        help="sincroniza localizações e resumos sem apagar perfis, eventos ou reviews",
    )
    args = parser.parse_args()

    rnd = random.Random(args.seed)
    pois = load_pois()
    poi_locations = load_poi_locations()
    categories = sorted({p["categoria"] for p in pois})

    if args.sync_pois:
        with MongoDBRepository(database_name=args.database, create_indexes=False) as repo:
            repo.ensure_schema_validation()
            synced = sync_poi_locations(repo, poi_locations)
            repo.ensure_indexes()
            repo.refresh_poi_review_summaries(repo.get_poi_ids_with_location())
            print(
                f"Sincronizadas {synced:,} localizações e resumos; "
                "perfis, eventos e reviews foram preservados."
            )
        return

    with MongoDBRepository(database_name=args.database, create_indexes=False) as repo:
        print(f"Base de dados: {repo.db.name}")
        if args.reset:
            for coll in (repo._profiles, repo._interactions, repo._reviews, repo._pois):
                coll.drop()
        elif any(
            coll.estimated_document_count() > 0
            for coll in (repo._profiles, repo._interactions, repo._reviews)
        ):
            raise SystemExit("As collections já têm dados. Usar --reset para recriar.")
        repo.ensure_schema_validation()

        location_count = sync_poi_locations(repo, poi_locations)
        print(f"Localizações GeoJSON carregadas: {location_count:,}")

        print(f"A gerar dados para {args.users:,} utilizadores e {len(pois)} POIs...")
        profiles = make_profiles(args.users, categories, rnd)
        insert_batches(repo._profiles, [profiles[i:i + BATCH] for i in range(0, len(profiles), BATCH)], "user_profiles")
        insert_batches(repo._interactions, make_interactions(args.interactions, profiles, pois, rnd), "user_interactions")

        reviews = make_reviews(args.reviews, args.users, pois, rnd)
        insert_batches(repo._reviews, [reviews[i:i + BATCH] for i in range(0, len(reviews), BATCH)], "reviews")
        repo.refresh_poi_review_summaries(list({review["poi_id"] for review in reviews}))
        review_events = [
            {
                "event_id": str(UUID(int=rnd.getrandbits(128), version=4)),
                "user_id": r["user_id"],
                "event_type": "review",
                "context": {"poi_id": r["poi_id"]},
                "timestamp": r["created_at"],
            }
            for r in reviews
        ]
        insert_batches(repo._interactions, [review_events[i:i + BATCH] for i in range(0, len(review_events), BATCH)], "eventos review")

        print("A criar índices...")
        start = time.perf_counter()
        repo.ensure_indexes()
        print(f"  índices criados em {time.perf_counter() - start:.1f}s")

        stats = repo.db.command("dbStats")
        print(
            f"Concluído: {repo._interactions.estimated_document_count():,} interações, "
            f"{repo._reviews.estimated_document_count():,} reviews, "
            f"{repo._profiles.estimated_document_count():,} perfis | "
            f"dados {stats['dataSize'] / 1e6:.1f} MB, índices {stats['indexSize'] / 1e6:.1f} MB"
        )


if __name__ == "__main__":
    main()
