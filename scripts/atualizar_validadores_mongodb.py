"""
Aplica os validadores $jsonSchema atuais (app/repositories/nosql/mongodb_schemas.py) às
collections da base MONGODB_DATABASE. Não altera nem apaga documentos: o validador só é
verificado nas escritas seguintes.

Correr depois de mudar os esquemas, por exemplo quando as reviews passaram a poder ter
só estrelas (campo "text" deixou de ser obrigatório):

    python scripts/atualizar_validadores_mongodb.py

Precisa do papel dbAdmin na base (comando collMod).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.repositories.nosql.mongodb_repository import MongoDBRepository  # noqa: E402

with MongoDBRepository(create_indexes=False) as repo:
    repo.ensure_schema_validation()
    for nome in ("user_profiles", "user_interactions", "reviews", "pois"):
        info = repo.db.command("listCollections", filter={"name": nome})["cursor"]["firstBatch"]
        obrigatorios = info[0]["options"]["validator"]["$jsonSchema"]["required"] if info else "-"
        print(f"{repo.db.name}.{nome}: campos obrigatórios = {obrigatorios}")
    print("Validadores atualizados.")
