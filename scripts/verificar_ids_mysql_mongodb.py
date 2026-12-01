"""Verifica se os ids batem certo entre o MySQL e o MongoDB (só leitura: não altera nada).

- POIs: os poi_id da coleção "pois" do MongoDB têm de existir na tabela poi do MySQL.
- Reviews: os user_id e poi_id das reviews têm de existir no MySQL.

Correr a partir da raiz do repositório:
    python -m scripts.verificar_ids_mysql_mongodb
"""

import os

from dotenv import load_dotenv
from pymongo import MongoClient

from app.repositories.mysql.mysql_repository import MySQLRepository

load_dotenv()

# --- MySQL --------------------------------------------------------------------
mysql = MySQLRepository()
pois_mysql = {linha["id"] for linha in mysql.ler("SELECT id FROM poi")}
users_mysql = {linha["id"] for linha in mysql.ler("SELECT id FROM utilizador")}
mysql.close()

# --- MongoDB ------------------------------------------------------------------
cliente = MongoClient(os.getenv("MONGODB_URI"), serverSelectionTimeoutMS=10000)
mongo = cliente[os.getenv("MONGODB_DATABASE", "smart_tourism")]
pois_mongo = set(mongo["pois"].distinct("poi_id"))
pois_com_localizacao = mongo["pois"].count_documents({"location": {"$exists": True}})
reviews_poi = set(mongo["reviews"].distinct("poi_id"))
reviews_user = set(mongo["reviews"].distinct("user_id"))
total_reviews = mongo["reviews"].count_documents({})
cliente.close()


def mostrar(descricao, em_falta):
    estado = "OK    " if not em_falta else "FALHA "
    exemplo = f"  (ex.: {sorted(em_falta)[:5]})" if em_falta else ""
    print(f"{estado}{descricao}: {len(em_falta)} em falta{exemplo}")


print(f"MySQL:   {len(pois_mysql)} POIs, {len(users_mysql)} utilizadores")
print(f"MongoDB: {len(pois_mongo)} POIs ({pois_com_localizacao} com localização), "
      f"{total_reviews} reviews\n")

mostrar("POIs do MongoDB que não existem no MySQL", pois_mongo - pois_mysql)
mostrar("POIs do MySQL sem documento no MongoDB", pois_mysql - pois_mongo)
mostrar("Reviews de POIs que não existem no MySQL", reviews_poi - pois_mysql)
mostrar("Reviews de utilizadores que não existem no MySQL", reviews_user - users_mysql)