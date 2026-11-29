"""Fotografias dos POIs (Wikimedia Commons), guardadas em data/fotos.json.

Só guardamos a ligação e os créditos de cada foto, nunca a imagem.
Cada foto tem um 'tipo':
- "local" (ou sem tipo): o nome do sítio aparece no nome da fotografia;
- "zona": foi tirada ao lado do sítio, mas não sabemos se o mostra.
Na app, só as fotos "local" aparecem como foto do sítio, e só as que têm
mais palavras do nome do sítio (ex.: na "Praia de Matosinhos", uma foto do
"Bom Jesus de Matosinhos" só tem 1 palavra em comum, por isso fica de fora).
"""

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote

FICHEIRO_FOTOS = Path(__file__).resolve().parents[2] / "data" / "fotos.json"

# Palavras que não contam na comparação dos nomes
LIGACAO = {"de", "da", "do", "das", "dos", "e", "a", "o", "as", "os", "na", "no", "em", "ao"}


@lru_cache(maxsize=1)
def _todas() -> dict:
    """Lê o ficheiro uma vez e guarda-o em memória."""
    if not FICHEIRO_FOTOS.exists():
        return {}
    with open(FICHEIRO_FOTOS, encoding="utf-8") as f:
        return json.load(f)


def _palavras(texto: str) -> set[str]:
    """Palavras em minúsculas e sem acentos (ignora as pequenas e as de ligação)."""
    sem_acentos = "".join(c for c in unicodedata.normalize("NFD", texto.lower())
                          if unicodedata.category(c) != "Mn")
    return {p for p in re.findall(r"[a-z0-9]+", sem_acentos) if len(p) > 2 and p not in LIGACAO}


def _titulo(foto: dict) -> str:
    """Nome do ficheiro da foto, a partir da ligação (…/wiki/File:Praia_de_X.jpg)."""
    return unquote(foto.get("pagina", "").split("File:")[-1]).replace("_", " ")


def fotos_do_sitio(poi: dict) -> list[dict]:
    """Fotos do próprio sítio: só as que mais se parecem com o nome do POI."""
    fotos = [f for f in _todas().get(str(poi["id"]), []) if f.get("tipo", "local") == "local"]
    if not fotos:
        return []
    nome = _palavras(poi["nome"])
    pontos = [len(nome & _palavras(_titulo(f))) for f in fotos]
    melhor = max(pontos)
    return [f for f, p in zip(fotos, pontos) if p == melhor]


def fotos_arredores(poi: dict) -> list[dict]:
    """Fotos tiradas ao lado do sítio (para a secção 'Nos arredores')."""
    return [f for f in _todas().get(str(poi["id"]), []) if f.get("tipo") == "zona"]


def foto_principal(poi: dict) -> dict | None:
    """A melhor foto do sítio, ou None se não houver."""
    fotos = fotos_do_sitio(poi)
    return fotos[0] if fotos else None