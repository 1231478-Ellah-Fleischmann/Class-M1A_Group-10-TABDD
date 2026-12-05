"""
Repositório MongoDB: perfis, histórico, avaliações, reviews e localização dos POIs.

Collections:
- user_profiles      um documento por utilizador (preferências)
- user_interactions  um documento por evento (pesquisa, visualização, ...), só acrescenta
- reviews            avaliações e texto completo, com respostas embutidas
- pois               GeoJSON, resumo de ratings e subconjunto de reviews recentes

user_id e poi_id são referências lógicas aos ids do MySQL (utilizador.id e poi.id).
"""

import os
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from bson import ObjectId
from bson.errors import InvalidId
from dotenv import load_dotenv
from pymongo import ASCENDING, DESCENDING, MongoClient, UpdateOne
from pymongo.collection import Collection
from pymongo.errors import CollectionInvalid

from app.repositories.nosql.mongodb_schemas import (
    EVENT_TYPES,
    MAX_RECENT_REVIEWS,
    MAX_REPLIES,
    POIS_SCHEMA,
    REVIEWS_SCHEMA,
    USER_INTERACTIONS_SCHEMA,
    USER_PROFILES_SCHEMA,
)

PROFILES = "user_profiles"
INTERACTIONS = "user_interactions"
REVIEWS = "reviews"
POIS = "pois"

# Nome dos índices (usados também nos benchmarks com hint())
IX_INTERACTIONS_USER_TS = "user_id_1_timestamp_-1"
IX_INTERACTIONS_TYPE_TS = "event_type_1_timestamp_-1"

# Padrão Polymorphic em reviews: uma avaliação pode ter só estrelas (sem "text")
# ou estrelas e comentário. Só as que têm comentário contam como comentários do POI.
WITH_TEXT = {"text": {"$type": "string"}}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _to_object_id(review_id: str | ObjectId) -> ObjectId:
    if isinstance(review_id, ObjectId):
        return review_id
    try:
        return ObjectId(review_id)
    except (InvalidId, TypeError) as exc:
        raise ValueError(f"review_id inválido: {review_id!r}") from exc


class MongoDBRepository:
    """Acesso às preferências, ao histórico de atividade e às reviews no MongoDB."""

    def __init__(
        self,
        uri: str | None = None,
        database_name: str | None = None,
        create_indexes: bool = True,
    ) -> None:
        load_dotenv()

        uri = uri or os.getenv("MONGODB_URI")
        database_name = database_name or os.getenv("MONGODB_DATABASE")
        if not uri:
            raise ValueError("MONGODB_URI não está definida (ver .env.example).")
        if not database_name:
            raise ValueError("MONGODB_DATABASE não está definida (ver .env.example).")

        self._client = MongoClient(uri, serverSelectionTimeoutMS=10_000, tz_aware=True)
        self.db = self._client[database_name]
        self._profiles: Collection = self.db[PROFILES]
        self._interactions: Collection = self.db[INTERACTIONS]
        self._reviews: Collection = self.db[REVIEWS]
        self._pois: Collection = self.db[POIS]

        if create_indexes:
            self.ensure_indexes()

    # ------------------------------------------------------------------ setup

    def ensure_indexes(self) -> None:
        """Cria os índices usados pelas consultas da aplicação (operação idempotente)."""
        self._profiles.create_index([("user_id", ASCENDING)], unique=True)

        self._interactions.create_index([("event_id", ASCENDING)], unique=True)
        # histórico de um utilizador, do mais recente para o mais antigo
        self._interactions.create_index(
            [("user_id", ASCENDING), ("timestamp", DESCENDING)],
            name=IX_INTERACTIONS_USER_TS,
        )
        # popularidade: eventos de um tipo num intervalo de tempo (ex.: views dos últimos 7 dias)
        self._interactions.create_index(
            [("event_type", ASCENDING), ("timestamp", DESCENDING)],
            name=IX_INTERACTIONS_TYPE_TS,
        )

        # um utilizador escreve no máximo uma review por POI;
        # este índice serve também a consulta "reviews de um utilizador"
        self._reviews.create_index(
            [("user_id", ASCENDING), ("poi_id", ASCENDING)], unique=True
        )
        # reviews de um POI, das mais recentes para as mais antigas
        self._reviews.create_index([("poi_id", ASCENDING), ("created_at", DESCENDING)])
        self._pois.create_index([("poi_id", ASCENDING)], unique=True)
        self._pois.create_index([("location", "2dsphere")])

    def ensure_schema_validation(self) -> None:
        """Aplica os validadores $jsonSchema às collections (cria-as se não existirem)."""
        for name, schema in (
            (PROFILES, USER_PROFILES_SCHEMA),
            (INTERACTIONS, USER_INTERACTIONS_SCHEMA),
            (REVIEWS, REVIEWS_SCHEMA),
            (POIS, POIS_SCHEMA),
        ):
            try:
                self.db.create_collection(name, validator={"$jsonSchema": schema})
            except CollectionInvalid:
                self.db.command(
                    "collMod",
                    name,
                    validator={"$jsonSchema": schema},
                    validationLevel="strict",
                    validationAction="error",
                )

    # --------------------------------------------------------------- perfis

    def get_profile(self, user_id: int) -> dict[str, Any] | None:
        return self._profiles.find_one({"user_id": user_id}, {"_id": 0})

    def save_profile(
        self,
        user_id: int,
        interests: list[str],
        travel_style: str | None = None,
        budget_level: str | None = None,
        preferred_activities: list[str] | None = None,
    ) -> None:
        """
        Cria ou atualiza o perfil (upsert).
        interests: nomes de categorias do MySQL (categoria.nome), ex. ["museu", "praia"];
        são usados nas recomendações de utilizadores novos (cold start).
        """
        now = _utcnow()
        self._profiles.update_one(
            {"user_id": user_id},
            {
                "$set": {
                    "interests": list(dict.fromkeys(interests)),
                    "travel_style": travel_style,
                    "budget_level": budget_level,
                    "preferred_activities": preferred_activities or [],
                    "updated_at": now,
                },
                "$setOnInsert": {"created_at": now},
            },
            upsert=True,
        )

    def add_interest(self, user_id: int, interest: str) -> bool:
        """Acrescenta um interesse sem duplicar ($addToSet). Devolve False se o perfil não existir."""
        result = self._profiles.update_one(
            {"user_id": user_id},
            {"$addToSet": {"interests": interest}, "$set": {"updated_at": _utcnow()}},
        )
        return result.matched_count == 1

    def remove_interest(self, user_id: int, interest: str) -> bool:
        result = self._profiles.update_one(
            {"user_id": user_id},
            {"$pull": {"interests": interest}, "$set": {"updated_at": _utcnow()}},
        )
        return result.matched_count == 1

    def delete_profile(self, user_id: int) -> bool:
        return self._profiles.delete_one({"user_id": user_id}).deleted_count == 1

    # ------------------------------------------------------------ interações

    def record_interaction(
        self,
        user_id: int,
        event_type: str,
        context: dict[str, Any] | None = None,
        timestamp: datetime | None = None,
    ) -> str:
        """Regista um evento e devolve o event_id gerado (UUID)."""
        if event_type not in EVENT_TYPES:
            raise ValueError(f"event_type inválido: {event_type!r}. Válidos: {EVENT_TYPES}")
        event_id = str(uuid4())
        self._interactions.insert_one(
            {
                "event_id": event_id,
                "user_id": user_id,
                "event_type": event_type,
                "context": context or {},
                "timestamp": timestamp or _utcnow(),
            }
        )
        return event_id

    def record_search(
        self,
        user_id: int,
        query: str,
        result_poi_ids: list[int] | None = None,
        filters: dict[str, Any] | None = None,
    ) -> str:
        context: dict[str, Any] = {"query": query}
        if result_poi_ids is not None:
            context["result_poi_ids"] = result_poi_ids[:10]  # só o topo, para não crescer
        if filters:
            context["filters"] = filters
        return self.record_interaction(user_id, "search", context)

    def record_view(self, user_id: int, poi_id: int, source: str | None = None) -> str:
        """source: de onde veio a visualização (search, recommendation, similar, map, ...)."""
        context: dict[str, Any] = {"poi_id": poi_id}
        if source:
            context["source"] = source
        return self.record_interaction(user_id, "view", context)

    def get_recent_interactions(
        self,
        user_id: int,
        limit: int = 20,
        before: datetime | None = None,
        event_type: str | None = None,
    ) -> list[dict[str, Any]]:
        """
        Histórico de atividade, do mais recente para o mais antigo.
        Paginação por cursor: passar em `before` o timestamp do último elemento da página anterior
        (continua a usar o índice (user_id, timestamp), ao contrário de skip()).
        """
        if limit < 1:
            raise ValueError("limit tem de ser pelo menos 1.")
        query: dict[str, Any] = {"user_id": user_id}
        if before is not None:
            query["timestamp"] = {"$lt": before}
        if event_type is not None:
            query["event_type"] = event_type
        cursor = (
            self._interactions.find(query, {"_id": 0})
            .sort("timestamp", DESCENDING)
            .limit(limit)
        )
        return list(cursor)

    def get_recently_viewed_poi_ids(self, user_id: int, limit: int = 50) -> list[int]:
        """POIs vistos pelo utilizador (sem repetidos, mais recentes primeiro). Usado para não recomendar."""
        pipeline = [
            {"$match": {"user_id": user_id, "event_type": "view"}},
            {"$sort": {"timestamp": DESCENDING}},
            {"$group": {"_id": "$context.poi_id", "last_view": {"$first": "$timestamp"}}},
            {"$sort": {"last_view": DESCENDING}},
            {"$limit": limit},
        ]
        return [doc["_id"] for doc in self._interactions.aggregate(pipeline) if doc["_id"] is not None]

    def get_recent_searches(self, user_id: int, limit: int = 10) -> list[str]:
        """Textos das últimas pesquisas (sem repetidos)."""
        docs = self.get_recent_interactions(user_id, limit=limit * 3, event_type="search")
        queries = [d["context"].get("query") for d in docs if d.get("context")]
        return list(dict.fromkeys(q for q in queries if q))[:limit]

    def most_viewed_pois(self, days: int = 7, limit: int = 10) -> list[dict[str, Any]]:
        """POIs mais vistos nos últimos `days` dias (recomendação por popularidade / cold start)."""
        since = _utcnow() - timedelta(days=days)
        pipeline = [
            {"$match": {"event_type": "view", "timestamp": {"$gte": since}}},
            {"$group": {"_id": "$context.poi_id", "views": {"$sum": 1}, "users": {"$addToSet": "$user_id"}}},
            {"$project": {"_id": 0, "poi_id": "$_id", "views": 1, "unique_users": {"$size": "$users"}}},
            {"$sort": {"views": DESCENDING}},
            {"$limit": limit},
        ]
        return list(self._interactions.aggregate(pipeline))

    def top_searches(self, days: int = 30, limit: int = 10) -> list[dict[str, Any]]:
        """Pesquisas mais frequentes (texto normalizado em minúsculas)."""
        since = _utcnow() - timedelta(days=days)
        pipeline = [
            {"$match": {"event_type": "search", "timestamp": {"$gte": since}}},
            {"$group": {"_id": {"$toLower": "$context.query"}, "count": {"$sum": 1}}},
            {"$project": {"_id": 0, "query": "$_id", "count": 1}},
            {"$sort": {"count": DESCENDING}},
            {"$limit": limit},
        ]
        return list(self._interactions.aggregate(pipeline))

    def get_activity_summary(self, user_id: int) -> dict[str, int]:
        """Número de eventos por tipo (para a página do perfil)."""
        pipeline = [
            {"$match": {"user_id": user_id}},
            {"$group": {"_id": "$event_type", "n": {"$sum": 1}}},
        ]
        return {d["_id"]: d["n"] for d in self._interactions.aggregate(pipeline)}

    # ---------------------------------------------------------- POIs / GeoJSON

    def upsert_poi_location(self, poi_id: int, longitude: float, latitude: float) -> None:
        """Guarda a localização GeoJSON de um POI, preservando o resumo de avaliações."""
        if not -180 <= longitude <= 180 or not -90 <= latitude <= 90:
            raise ValueError("longitude/latitude fora dos limites válidos.")
        now = _utcnow()
        self._pois.update_one(
            {"poi_id": poi_id},
            {
                "$set": {
                    "location": {
                        "type": "Point",
                        "coordinates": [float(longitude), float(latitude)],
                    },
                    "updated_at": now,
                },
                "$setOnInsert": {
                    "poi_id": poi_id,
                    "rating_summary": {"average": None, "count": 0, "sum": 0},
                    "review_count": 0,
                    "recent_reviews": [],
                },
            },
            upsert=True,
        )

    def get_poi_ids_with_location(self) -> list[int]:
        """Ids dos POIs com coordenadas GeoJSON."""
        return [
            doc["poi_id"]
            for doc in self._pois.find(
                {"location": {"$exists": True}}, {"_id": 0, "poi_id": 1}
            )
        ]

    def get_poi_coordinates(self, poi_ids: list[int]) -> dict[int, tuple[float, float]]:
        """Devolve {poi_id: (latitude, longitude)} para os POIs encontrados."""
        if not poi_ids:
            return {}
        docs = self._pois.find(
            {"poi_id": {"$in": poi_ids}, "location.type": "Point"},
            {"_id": 0, "poi_id": 1, "location.coordinates": 1},
        )
        return {
            doc["poi_id"]: (
                float(doc["location"]["coordinates"][1]),
                float(doc["location"]["coordinates"][0]),
            )
            for doc in docs
        }

    def find_pois_nearby(
        self, longitude: float, latitude: float, max_distance_m: int = 5_000, limit: int = 20
    ) -> list[dict[str, Any]]:
        """Procura POIs próximos usando o índice GeoJSON 2dsphere."""
        if not -180 <= longitude <= 180 or not -90 <= latitude <= 90:
            raise ValueError("longitude/latitude fora dos limites válidos.")
        if max_distance_m < 0 or limit < 1:
            raise ValueError("max_distance_m tem de ser >= 0 e limit tem de ser >= 1.")
        cursor = self._pois.find(
            {
                "location": {
                    "$near": {
                        "$geometry": {
                            "type": "Point",
                            "coordinates": [float(longitude), float(latitude)],
                        },
                        "$maxDistance": max_distance_m,
                    }
                }
            },
            {"_id": 0, "poi_id": 1, "location": 1},
        ).limit(limit)
        return list(cursor)

    def get_poi_review_summary(self, poi_id: int) -> dict[str, Any] | None:
        """Resumo materializado e subconjunto recente embutido no documento do POI."""
        doc = self._pois.find_one(
            {"poi_id": poi_id},
            {"_id": 0, "rating_summary": 1, "review_count": 1, "recent_reviews": 1},
        )
        return doc

    def get_top_rated_pois(self, min_reviews: int = 20, limit: int = 20) -> list[dict[str, Any]]:
        """POIs com melhor média, lida do resumo materializado em cada POI (padrão Subset):
        consulta só a coleção pois (585 documentos), sem agregar a coleção reviews."""
        cursor = (
            self._pois.find(
                {"rating_summary.count": {"$gte": min_reviews}},
                {"_id": 0, "poi_id": 1, "rating_summary": 1},
            )
            .sort([("rating_summary.average", DESCENDING), ("rating_summary.count", DESCENDING)])
            .limit(limit)
        )
        return list(cursor)

    def _refresh_poi_review_summary(self, poi_id: int) -> None:
        """
        Reconstrói o resumo e o subset do POI a partir da collection reviews (fonte de verdade).
        Usado quando uma review é editada ou apagada: se a apagada estava entre as 5 recentes,
        é preciso ir buscar a 6.ª à collection reviews, o que o $slice não consegue fazer.
        """
        ratings = list(
            self._reviews.aggregate(
                [
                    {"$match": {"poi_id": poi_id, "rating": {"$type": "number"}}},
                    {
                        "$group": {
                            "_id": None,
                            "sum": {"$sum": "$rating"},
                            "count": {"$sum": 1},
                        }
                    },
                ]
            )
        )
        summary = (
            {
                "average": round(ratings[0]["sum"] / ratings[0]["count"], 2),
                "count": ratings[0]["count"],
                "sum": ratings[0]["sum"],
            }
            if ratings
            else {"average": None, "count": 0, "sum": 0}
        )
        recent = list(
            self._reviews.find(
                {"poi_id": poi_id, **WITH_TEXT},
                {"_id": 1, "user_id": 1, "rating": 1, "text": 1, "created_at": 1},
            )
            .sort("created_at", DESCENDING)
            .limit(MAX_RECENT_REVIEWS)
        )
        recent_reviews = [self._recent_review_summary(doc) for doc in recent]
        self._pois.update_one(
            {"poi_id": poi_id},
            {
                "$set": {
                    "rating_summary": summary,
                    "review_count": self._reviews.count_documents({"poi_id": poi_id, **WITH_TEXT}),
                    "recent_reviews": recent_reviews,
                    "updated_at": _utcnow(),
                },
                "$setOnInsert": {"poi_id": poi_id},
            },
            upsert=True,
        )

    def refresh_poi_review_summaries(self, poi_ids: list[int]) -> int:
        """Reconstrói os resumos de vários POIs em lote, incluindo reviews antigas sem rating."""
        if not poi_ids:
            return 0
        match = {"poi_id": {"$in": poi_ids}}
        summaries = {
            doc["_id"]: doc
            for doc in self._reviews.aggregate(
                [
                    {"$match": match},
                    {
                        "$group": {
                            "_id": "$poi_id",
                            # review_count = número de comentários (reviews com texto)
                            "review_count": {
                                "$sum": {"$cond": [{"$eq": [{"$type": "$text"}, "string"]}, 1, 0]}
                            },
                            "average": {"$avg": "$rating"},
                            "rating_sum": {"$sum": "$rating"},
                            "rating_count": {
                                "$sum": {"$cond": [{"$isNumber": "$rating"}, 1, 0]}
                            },
                        }
                    },
                ]
            )
        }
        recent_by_poi = {
            doc["_id"]: doc["recent_reviews"]
            for doc in self._reviews.aggregate(
                [
                    {"$match": {**match, **WITH_TEXT}},
                    {"$sort": {"created_at": DESCENDING}},
                    {
                        "$group": {
                            "_id": "$poi_id",
                            "recent_reviews": {
                                "$push": {
                                    "review_id": {"$toString": "$_id"},
                                    "user_id": "$user_id",
                                    "rating": "$rating",
                                    "text": {"$substrCP": ["$text", 0, 280]},
                                    "created_at": "$created_at",
                                }
                            },
                        }
                    },
                    {
                        "$project": {
                            "recent_reviews": {"$slice": ["$recent_reviews", MAX_RECENT_REVIEWS]}
                        }
                    },
                ]
            )
        }
        now = _utcnow()
        updates = []
        for poi_id in poi_ids:
            summary = summaries.get(poi_id, {})
            average = summary.get("average")
            updates.append(
                UpdateOne(
                    {"poi_id": poi_id},
                    {
                        "$set": {
                            "rating_summary": {
                                "average": round(float(average), 2) if average is not None else None,
                                "count": summary.get("rating_count", 0),
                                "sum": summary.get("rating_sum", 0),
                            },
                            "review_count": summary.get("review_count", 0),
                            "recent_reviews": recent_by_poi.get(poi_id, []),
                            "updated_at": now,
                        },
                        "$setOnInsert": {"poi_id": poi_id},
                    },
                    upsert=True,
                )
            )
        self._pois.bulk_write(updates, ordered=False)
        return len(updates)

    # ---------------------------------------------------------------- reviews

    def create_review(
        self,
        user_id: int,
        poi_id: int,
        text: str | None,
        rating: int,
        title: str | None = None,
        tags: list[str] | None = None,
        language: str = "pt",
    ) -> str:
        """
        Cria a avaliação de um utilizador para um POI e devolve o seu id.
        Polymorphic: com `text` vazio ou None fica só a avaliação (estrelas), sem o campo text.
        Lança pymongo.errors.DuplicateKeyError se o utilizador já tiver avaliado esse POI.
        """
        if type(rating) is not int or not 1 <= rating <= 5:
            raise ValueError("rating tem de ser um número inteiro entre 1 e 5.")
        text = (text or "").strip() or None
        now = _utcnow()
        doc = {
            "user_id": user_id,
            "poi_id": poi_id,
            "rating": rating,
            "title": title,
            **({"text": text} if text else {}),
            "tags": tags or [],
            "language": language,
            "replies": [],
            "reply_count": 0,
            "created_at": now,
            "updated_at": now,
        }
        review_id = self._reviews.insert_one(doc).inserted_id
        self._add_review_to_poi(poi_id, {"_id": review_id, **doc})
        self.record_interaction(user_id, "review", {"poi_id": poi_id, "review_id": str(review_id)})
        return str(review_id)

    def _add_review_to_poi(self, poi_id: int, review: dict[str, Any]) -> None:
        """
        Atualiza o documento do POI quando entra uma review nova (padrões Subset e Computed).

        1. $push com $position 0 + $slice: a review nova entra no início de recent_reviews e,
           se já houver MAX_RECENT_REVIEWS, a mais antiga sai. O array nunca passa do limite.
        2. $inc: soma, contagem de ratings e número de reviews pré-calculados (Computed),
           sem reler a collection reviews.
        3. A média é recalculada a partir de sum/count do próprio documento (update com pipeline),
           por isso fica certa mesmo com duas reviews a entrar ao mesmo tempo.

        Documentos antigos sem rating_summary.sum (ou POIs sem documento) são reconstruídos
        a partir da collection reviews, que é a fonte de verdade.
        """
        update: dict[str, Any] = {
            "$inc": {"rating_summary.count": 1, "rating_summary.sum": review["rating"]},
            "$set": {"updated_at": _utcnow()},
        }
        if review.get("text"):   # só as avaliações com comentário entram no subset
            update["$push"] = {
                "recent_reviews": {
                    "$each": [self._recent_review_summary(review)],
                    "$position": 0,
                    "$slice": MAX_RECENT_REVIEWS,
                }
            }
            update["$inc"]["review_count"] = 1
        result = self._pois.update_one(
            {"poi_id": poi_id, "rating_summary.sum": {"$exists": True}}, update
        )
        if result.matched_count == 0:
            self._refresh_poi_review_summary(poi_id)
            return
        self._pois.update_one(
            {"poi_id": poi_id},
            [
                {
                    "$set": {
                        "rating_summary.average": {
                            "$round": [
                                {"$divide": ["$rating_summary.sum", "$rating_summary.count"]},
                                2,
                            ]
                        }
                    }
                }
            ],
        )

    @staticmethod
    def _recent_review_summary(review: dict[str, Any]) -> dict[str, Any]:
        """Cópia resumida de uma review para o array recent_reviews do POI."""
        return {
            "review_id": str(review["_id"]),
            "user_id": review["user_id"],
            **({"rating": review["rating"]} if isinstance(review.get("rating"), int) else {}),
            "text": review["text"][:280],
            "created_at": review["created_at"],
        }

    def get_review(self, review_id: str | ObjectId) -> dict[str, Any] | None:
        doc = self._reviews.find_one({"_id": _to_object_id(review_id)})
        return self._review_out(doc) if doc else None

    def get_user_review_for_poi(self, user_id: int, poi_id: int) -> dict[str, Any] | None:
        doc = self._reviews.find_one({"user_id": user_id, "poi_id": poi_id})
        return self._review_out(doc) if doc else None

    def get_reviews_for_poi(
        self,
        poi_id: int,
        limit: int = 10,
        before: datetime | None = None,
        with_text: bool = False,
    ) -> list[dict[str, Any]]:
        """Reviews de um POI, mais recentes primeiro (paginação por cursor em created_at).
        with_text=True devolve só as que têm comentário (as só com estrelas ficam de fora)."""
        query: dict[str, Any] = {"poi_id": poi_id, **(WITH_TEXT if with_text else {})}
        if before is not None:
            query["created_at"] = {"$lt": before}
        cursor = self._reviews.find(query).sort("created_at", DESCENDING).limit(limit)
        return [self._review_out(d) for d in cursor]

    def get_reviews_by_user(self, user_id: int, limit: int = 50) -> list[dict[str, Any]]:
        cursor = self._reviews.find({"user_id": user_id}).sort("created_at", DESCENDING).limit(limit)
        return [self._review_out(d) for d in cursor]

    def count_reviews_for_poi(self, poi_id: int) -> int:
        return self._reviews.count_documents({"poi_id": poi_id})

    def update_review(
        self,
        review_id: str | ObjectId,
        user_id: int,
        text: str | None = None,
        title: str | None = None,
        tags: list[str] | None = None,
        rating: int | None = None,
    ) -> bool:
        """Só o autor pode editar (o filtro inclui user_id). Devolve False se não encontrou.
        text=None mantém o comentário; text="" remove-o (fica só a avaliação com estrelas)."""
        changes: dict[str, Any] = {"updated_at": _utcnow()}
        unset: dict[str, str] = {}
        if text is not None:
            if text.strip():
                changes["text"] = text.strip()
            else:
                unset["text"] = ""
        if title is not None:
            changes["title"] = title
        if tags is not None:
            changes["tags"] = tags
        if rating is not None:
            if type(rating) is not int or not 1 <= rating <= 5:
                raise ValueError("rating tem de ser um número inteiro entre 1 e 5.")
            changes["rating"] = rating
        result = self._reviews.update_one(
            {"_id": _to_object_id(review_id), "user_id": user_id},
            {"$set": changes, **({"$unset": unset} if unset else {})},
        )
        if result.matched_count == 1:
            review = self._reviews.find_one({"_id": _to_object_id(review_id)}, {"poi_id": 1})
            if review:
                self._refresh_poi_review_summary(review["poi_id"])
        return result.matched_count == 1

    def delete_review(self, review_id: str | ObjectId, user_id: int) -> bool:
        """Só o autor pode apagar; o resumo materializado do POI é recalculado."""
        review = self._reviews.find_one(
            {"_id": _to_object_id(review_id), "user_id": user_id}, {"poi_id": 1}
        )
        result = self._reviews.delete_one({"_id": _to_object_id(review_id), "user_id": user_id})
        if result.deleted_count == 1 and review:
            self._refresh_poi_review_summary(review["poi_id"])
        return result.deleted_count == 1

    def add_reply(self, review_id: str | ObjectId, user_id: int, text: str) -> bool:
        """
        Acrescenta uma resposta embutida na review.
        As respostas estão limitadas a MAX_REPLIES para o documento não crescer sem limite:
        o filtro só encontra a review se ainda houver espaço.
        """
        result = self._reviews.update_one(
            {"_id": _to_object_id(review_id), "reply_count": {"$lt": MAX_REPLIES}},
            {
                "$push": {"replies": {"user_id": user_id, "text": text, "created_at": _utcnow()}},
                "$inc": {"reply_count": 1},
            },
        )
        return result.modified_count == 1

    @staticmethod
    def _review_out(doc: dict[str, Any]) -> dict[str, Any]:
        doc = dict(doc)
        doc["review_id"] = str(doc.pop("_id"))
        return doc

    # ------------------------------------------------- consistência entre bases

    def delete_user_data(self, user_id: int) -> dict[str, int]:
        """
        Apaga tudo o que o MongoDB guarda de um utilizador.
        Chamado pelo serviço quando o utilizador é apagado no MySQL (não há FK entre bases).
        """
        poi_ids = self._reviews.distinct("poi_id", {"user_id": user_id})
        result = {
            "profiles": self._profiles.delete_many({"user_id": user_id}).deleted_count,
            "interactions": self._interactions.delete_many({"user_id": user_id}).deleted_count,
            "reviews": self._reviews.delete_many({"user_id": user_id}).deleted_count,
        }
        for poi_id in poi_ids:
            self._refresh_poi_review_summary(poi_id)
        return result

    def delete_poi_data(self, poi_id: int) -> int:
        """
        Apaga as reviews de um POI removido do MySQL.
        As interações antigas mantêm-se (são registo histórico); a aplicação ignora POIs inexistentes.
        """
        deleted = self._reviews.delete_many({"poi_id": poi_id}).deleted_count
        self._pois.delete_one({"poi_id": poi_id})
        return deleted

    # ------------------------------------------------------------------ outros

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "MongoDBRepository":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
