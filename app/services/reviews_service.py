"""Operações de avaliações e reviews guardadas no MongoDB."""

from typing import Any

from pymongo.errors import DuplicateKeyError, PyMongoError, WriteError

from app.services.historico_service import get_mongo


def reviews_do_poi(poi_id: int, limit: int = 5) -> tuple[list[dict[str, Any]], bool]:
    mongo = get_mongo()
    if not mongo:
        return [], False
    try:
        return mongo.get_reviews_for_poi(poi_id, limit=limit, with_text=True), True
    except PyMongoError as erro:
        print("Aviso: não foi possível ler as reviews do MongoDB:", erro)
        return [], False


def review_do_utilizador(
    user_id: int, poi_id: int
) -> tuple[dict[str, Any] | None, bool]:
    mongo = get_mongo()
    if not mongo:
        return None, False
    try:
        return mongo.get_user_review_for_poi(user_id, poi_id), True
    except PyMongoError as erro:
        print("Aviso: não foi possível ler a avaliação do MongoDB:", erro)
        return None, False


def guardar_review(
    user_id: int, poi_id: int, rating: int, text: str
) -> str | None:
    mongo = get_mongo()
    if not mongo:
        return "O MongoDB não está disponível."
    try:
        existing = mongo.get_user_review_for_poi(user_id, poi_id)
        if existing:
            updated = mongo.update_review(
                existing["review_id"],
                user_id=user_id,
                rating=rating,
                text=text,
            )
            if not updated:
                return "A avaliação já não está disponível para atualização."
        else:
            mongo.create_review(user_id, poi_id, text, rating=rating)
        return None
    except DuplicateKeyError:
        return "Já existe uma avaliação tua para este local. Atualiza a avaliação existente."
    except WriteError as erro:
        if erro.code == 121 and not text.strip():   # 121 = DocumentValidationFailure
            print("Aviso: o validador de 'reviews' ainda exige texto; correr "
                  "scripts/atualizar_validadores_mongodb.py")
            return "Escreve também um comentário para guardar a avaliação."
        print("Aviso: não foi possível guardar a avaliação no MongoDB:", erro)
        return "Não foi possível guardar a avaliação. Tenta novamente mais tarde."
    except PyMongoError as erro:
        print("Aviso: não foi possível guardar a avaliação no MongoDB:", erro)
        return "Não foi possível guardar a avaliação. Tenta novamente mais tarde."


def avaliacoes_do_utilizador(user_id: int) -> tuple[list[dict[str, Any]], bool]:
    mongo = get_mongo()
    if not mongo:
        return [], False
    try:
        return mongo.get_reviews_by_user(user_id), True
    except PyMongoError as erro:
        print("Aviso: não foi possível ler as avaliações do MongoDB:", erro)
        return [], False


def resumo_avaliacoes_poi(poi_id: int) -> tuple[dict[str, Any] | None, bool]:
    mongo = get_mongo()
    if not mongo:
        return None, False
    try:
        return mongo.get_poi_review_summary(poi_id), True
    except PyMongoError as erro:
        print("Aviso: não foi possível ler o resumo de avaliações do MongoDB:", erro)
        return None, False

def melhores_avaliados(min_avaliacoes: int = 20, limite: int = 20) -> tuple[list[dict[str, Any]], bool]:
    """POIs com melhor média de avaliações: [{"poi_id", "rating_summary"}], da melhor para a pior."""
    mongo = get_mongo()
    if not mongo:
        return [], False
    try:
        return mongo.get_top_rated_pois(min_reviews=min_avaliacoes, limit=limite), True
    except PyMongoError as erro:
        print("Aviso: não foi possível ler os locais mais bem avaliados do MongoDB:", erro)
        return [], False


def preferencia_interesses(user_id: int) -> tuple[dict[str, Any] | None, bool]:
    mongo = get_mongo()
    if not mongo:
        return None, False
    try:
        return mongo.get_profile(user_id), True
    except PyMongoError as erro:
        print("Aviso: não foi possível ler o perfil do MongoDB:", erro)
        return None, False


def guardar_interesses(user_id: int, interests: list[str]) -> str | None:
    mongo = get_mongo()
    if not mongo:
        return "O MongoDB não está disponível."
    try:
        profile = mongo.get_profile(user_id) or {}
        mongo.save_profile(
            user_id,
            interests,
            travel_style=profile.get("travel_style"),
            budget_level=profile.get("budget_level"),
            preferred_activities=profile.get("preferred_activities", []),
        )
        return None
    except PyMongoError as erro:
        print("Aviso: não foi possível guardar as preferências no MongoDB:", erro)
        return "Não foi possível guardar as preferências. Tenta novamente mais tarde."
