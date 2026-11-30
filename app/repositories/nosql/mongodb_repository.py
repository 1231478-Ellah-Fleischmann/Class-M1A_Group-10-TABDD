"""
Repositório MongoDB: preferências, histórico de atividade e reviews dos utilizadores.

Collections:
- user_profiles      um documento por utilizador (preferências)
- user_interactions  um documento por evento (pesquisa, visualização, ...), só acrescenta
- reviews            texto das reviews de POIs, com respostas embutidas

user_id e poi_id são referências lógicas aos ids do MySQL (utilizador.id e poi.id).
O valor numérico do rating (1 a 5) fica só no MySQL (tabela rating).
"""

import os
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from bson import ObjectId
from bson.errors import InvalidId
from dotenv import load_dotenv
from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.collection import Collection
from pymongo.errors import CollectionInvalid

from app.repositories.nosql.mongodb_schemas import (
    EVENT_TYPES,
    MAX_REPLIES,
    REVIEWS_SCHEMA,
    USER_INTERACTIONS_SCHEMA,
    USER_PROFILES_SCHEMA,
)

PROFILES = "user_profiles"
INTERACTIONS = "user_interactions"
REVIEWS = "reviews"

# Nome dos índices (usados também nos benchmarks com hint())
IX_INTERACTIONS_USER_TS = "user_id_1_timestamp_-1"
IX_INTERACTIONS_TYPE_TS = "event_type_1_timestamp_-1"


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

        # um utilizador escreve no máximo uma review por POI (tal como o rating no MySQL);
        # este índice serve também a consulta "reviews de um utilizador"
        self._reviews.create_index(
            [("user_id", ASCENDING), ("poi_id", ASCENDING)], unique=True
        )
        # reviews de um POI, das mais recentes para as mais antigas
        self._reviews.create_index([("poi_id", ASCENDING), ("created_at", DESCENDING)])

    def ensure_schema_validation(self) -> None:
        """Aplica os validadores $jsonSchema às collections (cria-as se não existirem)."""
        for name, schema in (
            (PROFILES, USER_PROFILES_SCHEMA),
            (INTERACTIONS, USER_INTERACTIONS_SCHEMA),
            (REVIEWS, REVIEWS_SCHEMA),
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

    # ---------------------------------------------------------------- reviews

    def create_review(
        self,
        user_id: int,
        poi_id: int,
        text: str,
        title: str | None = None,
        tags: list[str] | None = None,
        language: str = "pt",
    ) -> str:
        """
        Cria a review de um utilizador para um POI e devolve o seu id.
        Lança pymongo.errors.DuplicateKeyError se o utilizador já tiver review desse POI.
        O valor do rating (1 a 5) é guardado no MySQL; aqui fica só o texto.
        """
        now = _utcnow()
        doc = {
            "user_id": user_id,
            "poi_id": poi_id,
            "title": title,
            "text": text,
            "tags": tags or [],
            "language": language,
            "replies": [],
            "reply_count": 0,
            "created_at": now,
            "updated_at": now,
        }
        review_id = self._reviews.insert_one(doc).inserted_id
        self.record_interaction(user_id, "review", {"poi_id": poi_id, "review_id": str(review_id)})
        return str(review_id)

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
    ) -> list[dict[str, Any]]:
        """Reviews de um POI, mais recentes primeiro (paginação por cursor em created_at)."""
        query: dict[str, Any] = {"poi_id": poi_id}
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
    ) -> bool:
        """Só o autor pode editar (o filtro inclui user_id). Devolve False se não encontrou."""
        changes: dict[str, Any] = {"updated_at": _utcnow()}
        if text is not None:
            changes["text"] = text
        if title is not None:
            changes["title"] = title
        if tags is not None:
            changes["tags"] = tags
        result = self._reviews.update_one(
            {"_id": _to_object_id(review_id), "user_id": user_id}, {"$set": changes}
        )
        return result.matched_count == 1

    def delete_review(self, review_id: str | ObjectId, user_id: int) -> bool:
        """Só o autor pode apagar. O rating correspondente no MySQL é gerido pelo serviço."""
        result = self._reviews.delete_one({"_id": _to_object_id(review_id), "user_id": user_id})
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
        return {
            "profiles": self._profiles.delete_many({"user_id": user_id}).deleted_count,
            "interactions": self._interactions.delete_many({"user_id": user_id}).deleted_count,
            "reviews": self._reviews.delete_many({"user_id": user_id}).deleted_count,
        }

    def delete_poi_data(self, poi_id: int) -> int:
        """
        Apaga as reviews de um POI removido do MySQL.
        As interações antigas mantêm-se (são registo histórico); a aplicação ignora POIs inexistentes.
        """
        return self._reviews.delete_many({"poi_id": poi_id}).deleted_count

    # ------------------------------------------------------------------ outros

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "MongoDBRepository":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
