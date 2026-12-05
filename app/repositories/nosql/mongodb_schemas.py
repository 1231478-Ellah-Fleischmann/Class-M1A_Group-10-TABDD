"""
Validadores $jsonSchema das collections MongoDB.

O MongoDB é flexível, mas isso não quer dizer "sem regras": os campos de que a aplicação
depende (user_id, event_type, timestamp, ...) são obrigatórios e têm tipo fixo, enquanto o
conteúdo de `context` continua livre e pode variar com o tipo de evento.
"""

# Tipos de evento do histórico de atividade
EVENT_TYPES = (
    "search",           # pesquisa em linguagem natural      context: {query, result_poi_ids?, filters?}
    "view",             # abriu a página de um POI           context: {poi_id, source?}
    "favorite_add",     # adicionou aos favoritos (MySQL)    context: {poi_id}
    "favorite_remove",  # removeu dos favoritos (MySQL)      context: {poi_id}
    "rating",           # avaliou um POI                    context: {poi_id, value}
    "review",           # escreveu uma review                context: {poi_id, review_id}
    "profile_update",   # alterou as preferências            context: {}
)

# Limite de respostas embutidas numa review (evita documentos a crescer sem limite)
MAX_REPLIES = 50

# Padrão Subset: número de reviews recentes copiadas para o documento do POI
MAX_RECENT_REVIEWS = 5

_INT = {"bsonType": ["int", "long"]}
_INT_POSITIVE = {"bsonType": ["int", "long"], "minimum": 1}
_STRING_OR_NULL = {"bsonType": ["string", "null"]}
_STRING_ARRAY = {"bsonType": "array", "items": {"bsonType": "string"}}

USER_PROFILES_SCHEMA = {
    "bsonType": "object",
    "required": ["user_id", "interests"],
    "properties": {
        "user_id": _INT_POSITIVE,
        "interests": _STRING_ARRAY,
        "travel_style": _STRING_OR_NULL,
        "budget_level": {"enum": ["low", "medium", "high", None]},
        "preferred_activities": _STRING_ARRAY,
        "created_at": {"bsonType": "date"},
        "updated_at": {"bsonType": "date"},
    },
}

USER_INTERACTIONS_SCHEMA = {
    "bsonType": "object",
    "required": ["event_id", "user_id", "event_type", "context", "timestamp"],
    "properties": {
        "event_id": {"bsonType": "string"},
        "user_id": _INT_POSITIVE,
        "event_type": {"enum": list(EVENT_TYPES)},
        "context": {
            "bsonType": "object",
            "properties": {
                "poi_id": _INT_POSITIVE,
                "query": {"bsonType": "string"},
            },
        },
        "timestamp": {"bsonType": "date"},
    },
}

REVIEWS_SCHEMA = {
    "bsonType": "object",
    "required": [
        # "text" não é obrigatório: Polymorphic (só estrelas, ou estrelas e comentário)
        "user_id", "poi_id", "rating", "created_at", "updated_at",
        "replies", "reply_count",
    ],
    "properties": {
        "user_id": _INT_POSITIVE,
        "poi_id": _INT_POSITIVE,
        "rating": {"bsonType": ["int", "long"], "minimum": 1, "maximum": 5},
        "title": _STRING_OR_NULL,
        "text": {"bsonType": "string", "minLength": 1, "maxLength": 5000},
        "tags": _STRING_ARRAY,
        "language": {"bsonType": "string"},
        "replies": {
            "bsonType": "array",
            "maxItems": MAX_REPLIES,
            "items": {
                "bsonType": "object",
                "required": ["user_id", "text", "created_at"],
                "properties": {
                    "user_id": _INT_POSITIVE,
                    "text": {"bsonType": "string", "minLength": 1},
                    "created_at": {"bsonType": "date"},
                },
            },
        },
        "reply_count": {**_INT, "minimum": 0, "maximum": MAX_REPLIES},
        "created_at": {"bsonType": "date"},
        "updated_at": {"bsonType": "date"},
    },
}

POIS_SCHEMA = {
    "bsonType": "object",
    "required": ["poi_id"],
    "properties": {
        "poi_id": _INT_POSITIVE,
        "location": {
            "bsonType": "object",
            "required": ["type", "coordinates"],
            "properties": {
                "type": {"enum": ["Point"]},
                "coordinates": {
                    "bsonType": "array",
                    "items": {"bsonType": "double"},
                    "minItems": 2,
                    "maxItems": 2,
                },
            },
        },
        # Padrão Computed: valores pré-calculados, atualizados a cada review
        # (sum e count permitem atualizar a média com $inc, sem reler as reviews)
        "rating_summary": {
            "bsonType": "object",
            "required": ["average", "count"],
            "properties": {
                "average": {"bsonType": ["double", "int", "long", "null"]},
                "count": {**_INT, "minimum": 0},
                "sum": {**_INT, "minimum": 0},
            },
        },
        "review_count": {**_INT, "minimum": 0},
        # Padrão Subset: só as MAX_RECENT_REVIEWS mais recentes (o resto fica em reviews)
        "recent_reviews": {
            "bsonType": "array",
            "maxItems": MAX_RECENT_REVIEWS,
            "items": {
                "bsonType": "object",
                "required": ["review_id", "user_id", "text", "created_at"],
                "properties": {
                    "review_id": {"bsonType": "string"},
                    "user_id": _INT_POSITIVE,
                    "rating": {"bsonType": ["int", "long"], "minimum": 1, "maximum": 5},
                    "text": {"bsonType": "string"},
                    "created_at": {"bsonType": "date"},
                },
            },
        },
        "updated_at": {"bsonType": "date"},
    },
}
