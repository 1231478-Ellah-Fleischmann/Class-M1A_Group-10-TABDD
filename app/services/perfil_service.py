"""Serviço do utilizador: conta/favoritos (MySQL), perfil/histórico (MongoDB) e Qdrant."""
from collections import Counter
import mysql.connector
from pymongo.errors import PyMongoError
from qdrant_client.models import RecommendStrategy

from app.services.historico_service import get_mongo
from app.services.pois_service import _juntar_detalhes, get_mysql
from app.services.recommendations import personalized_pois


def entrar(email: str) -> dict | None:
    """Login simples: devolve o utilizador com este email, ou None se não existir."""
    mysql_repo = get_mysql()
    if not mysql_repo:
        return None
    return mysql_repo.obter_utilizador_por_email(email.strip().lower())


def criar_conta(nome: str, email: str, pais: str | None = None) -> tuple[dict | None, str | None]:
    """Cria um utilizador no MySQL. Devolve (utilizador, None) ou (None, mensagem de erro)."""
    mysql_repo = get_mysql()
    if not mysql_repo:
        return None, "O MySQL não está disponível."
    email = email.strip().lower()
    if not nome.strip() or "@" not in email:
        return None, "Indica um nome e um email válidos."
    try:
        novo_id = mysql_repo.criar_utilizador(nome.strip(), email, pais or None)
    except mysql.connector.IntegrityError:
        return None, "Já existe uma conta com este email."
    return mysql_repo.obter_utilizador(novo_id), None


def obter_favoritos(user_id: int) -> list[int]:
    """Ids dos POIs favoritos do utilizador (MySQL)."""
    mysql_repo = get_mysql()
    return mysql_repo.listar_favoritos(user_id) if mysql_repo else []


def pois_favoritos(user_id: int) -> list[dict]:
    """Dados dos POIs favoritos (MySQL), do mais recente para o mais antigo,
    com a data em que cada um foi guardado."""
    mysql_repo = get_mysql()
    if not mysql_repo:
        return []
    datas = {l["poi_id"]: l["data_adicionado"]
             for l in mysql_repo.listar_favoritos_com_data(user_id)}
    return [{**d, "cidade": d["destino"], "origem": "mysql",
             "data_adicionado": datas[d["id"]]}
            for d in mysql_repo.obter_pois_por_ids(list(datas))]


def resumo_favoritos(favoritos: list[dict]) -> dict:
    """Números para o topo do perfil."""
    categorias = Counter(p["categoria"] for p in favoritos)
    return {
        "total": len(favoritos),
        "cidades": len({p["cidade"] for p in favoritos}),
        "categoria_top": categorias.most_common(1)[0][0] if categorias else None,
    }


def alternar_favorito(user_id: int, poi_id: int, guardar: bool) -> str | None:
    """Guarda ou remove um favorito. Devolve None se correu bem, ou uma mensagem de erro."""
    mysql_repo = get_mysql()
    if not mysql_repo:
        return "O MySQL não está disponível."
    if guardar:
        # O INSERT IGNORE do repositório não dá erro se o POI não existir; confirmamos antes.
        if mysql_repo.obter_poi(poi_id) is None:
            return "Este POI ainda não está no MySQL, por isso não pode ser guardado."
        mysql_repo.adicionar_favorito(user_id, poi_id)
    else:
        mysql_repo.remover_favorito(user_id, poi_id)
    return None


def recomendacoes_para(user_id: int, limit: int = 8, cidade: str | None = None) -> list[dict]:
    """Recomenda com favoritos, ratings, interesses e histórico do MongoDB."""
    favoritos = obter_favoritos(user_id)
    avaliacoes: dict[int, int] = {}
    vistos: list[int] = []
    interesses: list[str] = []
    mongo = get_mongo()
    if mongo:
        try:
            profile = mongo.get_profile(user_id)
            if profile:
                interesses = profile.get("interests", [])
            avaliacoes = {
                review["poi_id"]: review["rating"]
                for review in mongo.get_reviews_by_user(user_id)
                if isinstance(review.get("rating"), int)
            }
            vistos = mongo.get_recently_viewed_poi_ids(user_id)
        except PyMongoError as erro:
            print("Aviso: não foi possível obter dados Mongo para recomendações:", erro)

    resultados = personalized_pois(
        favoritos=favoritos,
        avaliacoes=avaliacoes,
        vistos=vistos,
        categorias_preferidas=interesses,
        limit=limit,
        cidade=cidade,
        estrategia=RecommendStrategy.BEST_SCORE,
    )
    return _juntar_detalhes(resultados)


if __name__ == "__main__":
    print("Email que não existe:", entrar("ninguem@exemplo.pt"))
    u = entrar("Utilizador1@exemplo.pt ")  # maiúsculas e espaço de propósito
    print("Login:", u)
    if u:
        favoritos = pois_favoritos(u["id"])
        print(f"\nFavoritos ({len(favoritos)}):")
        for p in favoritos[:10]:
            print(f"  {p['id']} {p['nome']} | {p['categoria']} | {p['cidade']}")
        print("\nRecomendações:")
        for p in recomendacoes_para(u["id"]):
            print(f"  [{p['origem']}] {p['id']} {p['nome']} | {p['categoria']} | {p['cidade']} "
                  f"| {p['score']:.3f}")
        print("\nRecomendações em Faro:")
        for p in recomendacoes_para(u["id"], limit=4, cidade="Faro"):
            print(f"  {p['nome']} | {p['categoria']}")