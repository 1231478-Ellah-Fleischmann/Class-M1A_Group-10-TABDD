"""Fotografias dos POIs (Wikimedia Commons), guardadas em data/fotos.json.

Só guardamos a ligação e os créditos de cada foto, nunca a imagem.
Cada foto tem um 'tipo':
- "wikipedia": a imagem principal do artigo da Wikipédia do sítio (a melhor; vem primeiro);
- "local" (ou sem tipo): o nome do sítio aparece no nome da fotografia;
- "zona": foi tirada ao lado do sítio, mas não sabemos se o mostra (secção "Nos arredores").
Os sítios sem foto própria (ex.: um passeio de barco) mostram uma foto ILUSTRATIVA do
tema ou da categoria (data/fotos_ilustrativas.json), assinalada como tal na app.
"""

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote

PASTA_DADOS = Path(__file__).resolve().parents[2] / "data"
FICHEIRO_FOTOS = PASTA_DADOS / "fotos.json"
FICHEIRO_ILUSTRATIVAS = PASTA_DADOS / "fotos_ilustrativas.json"

# Palavras que não contam na comparação dos nomes
LIGACAO = {"de", "da", "do", "das", "dos", "e", "a", "o", "as", "os", "na", "no", "em", "ao"}


def _ler(caminho: Path, vazio):
    if not caminho.exists():
        return vazio
    with open(caminho, encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=1)
def _todas() -> dict:
    """Lê o ficheiro das fotos uma vez e guarda-o em memória."""
    return _ler(FICHEIRO_FOTOS, {})


@lru_cache(maxsize=1)
def _ilustrativas() -> dict:
    """Fotos ilustrativas por tema e por categoria (lidas uma vez)."""
    return _ler(FICHEIRO_ILUSTRATIVAS, {"temas": [], "categorias": {}})


def _palavras(texto: str) -> set[str]:
    """Palavras em minúsculas e sem acentos (ignora as pequenas e as de ligação)."""
    sem_acentos = "".join(c for c in unicodedata.normalize("NFD", texto.lower())
                          if unicodedata.category(c) != "Mn")
    return {p for p in re.findall(r"[a-z0-9]+", sem_acentos) if len(p) > 2 and p not in LIGACAO}


def _titulo(foto: dict) -> str:
    """Nome do ficheiro da foto, a partir da ligação (…/wiki/File:Praia_de_X.jpg)."""
    return unquote(foto.get("pagina", "").split("File:")[-1]).replace("_", " ")


def fotos_do_sitio(poi: dict) -> list[dict]:
    """Fotos do próprio sítio: primeiro a da Wikipédia; depois as que mais se parecem
    com o nome do POI."""
    todas = _todas().get(str(poi["id"]), [])
    wikipedia = [f for f in todas if f.get("tipo") == "wikipedia"]
    locais = [f for f in todas if f.get("tipo", "local") == "local"]
    if locais:
        nome = _palavras(poi["nome"])
        pontos = [len(nome & _palavras(_titulo(f))) for f in locais]
        melhor = max(pontos)
        locais = [f for f, p in zip(locais, pontos) if p == melhor]
    return wikipedia + locais


def fotos_arredores(poi: dict) -> list[dict]:
    """Fotos tiradas ao lado do sítio (para a secção 'Nos arredores')."""
    return [f for f in _todas().get(str(poi["id"]), []) if f.get("tipo") == "zona"]


def foto_ilustrativa(poi: dict) -> dict | None:
    """Foto do tema (o primeiro cujas palavras aparecem no nome) ou, senão, da categoria.
    Vem marcada com "ilustrativa": True (não mostra o próprio sítio)."""
    dados = _ilustrativas()
    nome = _palavras(poi["nome"])
    for tema in dados.get("temas", []):
        if tema.get("foto") and nome & set(tema["palavras"]):
            return {**tema["foto"], "ilustrativa": True}
    foto = dados.get("categorias", {}).get(poi["categoria"])
    return {**foto, "ilustrativa": True} if foto else None


def foto_principal(poi: dict) -> dict | None:
    """A melhor foto do sítio; se não houver, uma foto ilustrativa; ou None."""
    fotos = fotos_do_sitio(poi)
    return fotos[0] if fotos else foto_ilustrativa(poi)