"""Fotografias dos POIs (Wikimedia Commons), guardadas em data/fotos.json.

Só guardamos a ligação e os créditos de cada foto, nunca a imagem.
Cada foto tem um 'tipo':
- "wikipedia": a imagem principal do artigo da Wikipédia do sítio (a melhor; vem primeiro);
- "local" (ou sem tipo): o nome do sítio aparece no nome da fotografia;
- "zona": foi tirada ao lado do sítio, mas não sabemos se o mostra (secção "Nos arredores").
Os sítios sem foto própria (ex.: um passeio de barco) mostram uma foto ILUSTRATIVA do
tema ou da categoria (data/fotos_ilustrativas.json), assinalada como tal na app.

O que se escolhe à mão na página "Rever fotos" (app/ui/rever_fotos.py):
- data/fotos_excluidas.json: fotos que nunca são usadas em lado nenhum;
- data/fotos_escolhidas.json: "trocadas" = fotos tiradas só de um local;
  "escolhidas" = a foto ilustrativa de cada local, guardada para não mudar sozinha.
"""

import json
import re
import unicodedata
from collections import Counter
from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote

PASTA_DADOS = Path(__file__).resolve().parents[2] / "data"
FICHEIRO_FOTOS = PASTA_DADOS / "fotos.json"
FICHEIRO_ILUSTRATIVAS = PASTA_DADOS / "fotos_ilustrativas.json"
FICHEIRO_EXCLUIDAS = PASTA_DADOS / "fotos_excluidas.json"
FICHEIRO_ESCOLHAS = PASTA_DADOS / "fotos_escolhidas.json"
FICHEIRO_POIS = PASTA_DADOS / "pois.json"

# Palavras que não contam na comparação dos nomes
LIGACAO = {"de", "da", "do", "das", "dos", "e", "a", "o", "as", "os", "na", "no", "em", "ao"}
# Nestas categorias não se usam temas: cada local recebe uma das várias fotos da categoria
SO_CATEGORIA = ("restaurante", "café", "bar")
# Nomes das cidades em inglês, como aparecem em muitos nomes de fotos da Commons
CIDADE_EM_INGLES = {"lisboa": "lisbon", "porto": "oporto"}


def _ler(caminho: Path, vazio):
    if not caminho.exists():
        return vazio
    with open(caminho, encoding="utf-8") as f:
        return json.load(f)


def _gravar(caminho: Path, dados) -> None:
    with open(caminho, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)


@lru_cache(maxsize=1)
def _excluidas() -> frozenset:
    """Endereços das fotos que nunca se usam (página 'Rever fotos')."""
    return frozenset(_ler(FICHEIRO_EXCLUIDAS, []))


@lru_cache(maxsize=1)
def _escolhas() -> dict:
    """{"trocadas": {id: [urls]}, "escolhidas": {id: url}} (página 'Rever fotos')."""
    dados = _ler(FICHEIRO_ESCOLHAS, {})
    return {"trocadas": dados.get("trocadas", {}), "escolhidas": dados.get("escolhidas", {})}


def _boas(fotos: list[dict], poi_id: int | None = None) -> list[dict]:
    """Tira da lista as fotos excluídas e (se for dado um local) as trocadas nesse local."""
    fora = set(_excluidas())
    if poi_id is not None:
        fora |= set(_escolhas()["trocadas"].get(str(poi_id), []))
    return [f for f in fotos if f and f["url"] not in fora]


@lru_cache(maxsize=1)
def _todas() -> dict:
    """Lê o ficheiro das fotos uma vez e guarda-o em memória."""
    return _ler(FICHEIRO_FOTOS, {})


@lru_cache(maxsize=1)
def _ilustrativas() -> dict:
    """Fotos ilustrativas por tema e por categoria (lidas uma vez)."""
    return _ler(FICHEIRO_ILUSTRATIVAS, {"temas": [], "categorias": {}})


@lru_cache(maxsize=1)
def _pois() -> list[dict]:
    """Os POIs do dataset (para repartir as fotos ilustrativas sem repetições)."""
    return _ler(FICHEIRO_POIS, [])


def _sem_acentos(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower())
                   if unicodedata.category(c) != "Mn")


def _palavras(texto: str) -> set[str]:
    """Palavras em minúsculas e sem acentos (ignora as pequenas e as de ligação)."""
    return {p for p in re.findall(r"[a-z0-9]+", _sem_acentos(texto))
            if len(p) > 2 and p not in LIGACAO}


def _titulo(foto: dict) -> str:
    """Nome do ficheiro da foto, a partir da ligação (…/wiki/File:Praia_de_X.jpg)."""
    return unquote(foto.get("pagina", "").split("File:")[-1]).replace("_", " ")


def fotos_do_sitio(poi: dict) -> list[dict]:
    """Fotos do próprio sítio: primeiro a da Wikipédia; depois as que mais se parecem
    com o nome do POI."""
    todas = _boas(_todas().get(str(poi["id"]), []), poi["id"])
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
    return [f for f in _boas(_todas().get(str(poi["id"]), []), poi["id"])
            if f.get("tipo") == "zona"]


def _tema(poi: dict) -> dict | None:
    """O primeiro tema cujas palavras aparecem no nome do POI (só fora de SO_CATEGORIA)."""
    if poi["categoria"] in SO_CATEGORIA:
        return None
    nome = _palavras(poi["nome"])
    for tema in _ilustrativas().get("temas", []):
        fotos = _boas(tema.get("fotos") or [tema.get("foto")])
        if fotos and nome & set(tema["palavras"]):
            return {**tema, "fotos": fotos}
    return None


def _candidatas(poi: dict) -> list[dict]:
    """Fotos ilustrativas possíveis para o local: as do tema (se tiver) ou as da categoria,
    sem as excluídas nem as trocadas neste local."""
    trocadas = set(_escolhas()["trocadas"].get(str(poi["id"]), []))
    tema = _tema(poi)
    if tema:
        fotos = [f for f in tema["fotos"] if f["url"] not in trocadas]
        if fotos:
            return fotos
    dados = _ilustrativas()
    fotos = _boas(dados.get("variedade", {}).get(poi["categoria"])
                  or [dados.get("categorias", {}).get(poi["categoria"])], poi["id"])
    return fotos


@lru_cache(maxsize=1)
def _cidades() -> frozenset:
    """Nomes das cidades do dataset, sem acentos (e em inglês, ex.: lisbon)."""
    nomes = {_sem_acentos(p["cidade"]) for p in _pois()}
    return frozenset(nomes | {CIDADE_EM_INGLES[c] for c in nomes if c in CIDADE_EM_INGLES})


@lru_cache(maxsize=None)
def _cidades_no_titulo(titulo: str) -> frozenset:
    """Cidades do dataset que aparecem no nome da foto."""
    texto = " " + " ".join(re.findall(r"[a-z0-9]+", _sem_acentos(titulo))) + " "
    return frozenset(c for c in _cidades() if f" {c} " in texto)


@lru_cache(maxsize=1)
def _urls_proprias() -> frozenset:
    """Fotos que são de um sítio concreto do dataset (ex.: Mercado do Bolhão)."""
    return frozenset(f["url"] for fotos in _todas().values() for f in fotos if f)


def _cidade_do_poi(poi: dict) -> set[str]:
    cidade = _sem_acentos(poi.get("cidade", ""))
    return {cidade, CIDADE_EM_INGLES.get(cidade, cidade)}


def _de_outro_sitio(foto: dict, poi: dict) -> bool:
    """A foto mostra outra cidade do dataset ou um sítio concreto (ex.: o Bolhão num
    mercado de Braga)?"""
    cidades = _cidades_no_titulo(_titulo(foto))
    return foto["url"] in _urls_proprias() or bool(cidades and not cidades & _cidade_do_poi(poi))


def _da_mesma_cidade(foto: dict, poi: dict) -> bool:
    return bool(_cidades_no_titulo(_titulo(foto)) & _cidade_do_poi(poi))


@lru_cache(maxsize=1)
def _atribuicao() -> dict:
    """{id do POI: foto ilustrativa} para todos os POIs sem foto própria.
    1) mantém as fotos já escolhidas (guardadas em fotos_escolhidas.json);
    2) aos outros dá a foto MENOS usada até aí, de preferência da mesma cidade e nunca de
       outra cidade ou de outro sítio concreto (a não ser que não haja mais nenhuma)."""
    escolhidas = _escolhas()["escolhidas"]
    precisam = [p for p in _pois() if not fotos_do_sitio(p)]
    usos, resultado = Counter(), {}
    for p in precisam:
        url = escolhidas.get(str(p["id"]))
        foto = next((f for f in _candidatas(p) if f["url"] == url), None)
        if foto:
            resultado[p["id"]] = foto
            usos[url] += 1
    for p in precisam:
        if p["id"] in resultado:
            continue
        fotos = _candidatas(p)
        if not fotos:
            continue
        _, foto = min(enumerate(fotos), key=lambda par: (_de_outro_sitio(par[1], p),
                                                          usos[par[1]["url"]],
                                                          not _da_mesma_cidade(par[1], p),
                                                          par[0]))
        resultado[p["id"]] = foto
        usos[foto["url"]] += 1
    return resultado


def foto_ilustrativa(poi: dict) -> dict | None:
    """Foto ilustrativa (não mostra o próprio sítio), marcada com "ilustrativa": True."""
    foto = _atribuicao().get(poi["id"])
    return {**foto, "ilustrativa": True} if foto else None


def foto_principal(poi: dict) -> dict | None:
    """A melhor foto do sítio; se não houver, uma foto ilustrativa; ou None."""
    fotos = fotos_do_sitio(poi)
    return fotos[0] if fotos else foto_ilustrativa(poi)


# ---------- página "Rever fotos" ----------

def recarregar() -> None:
    """Esquece o que estava em memória (depois de mudar os ficheiros das fotos)."""
    for funcao in (_excluidas, _escolhas, _todas, _ilustrativas, _pois, _cidades,
                   _cidades_no_titulo, _urls_proprias, _atribuicao):
        funcao.cache_clear()


def _gravar_escolhas(dados: dict) -> None:
    _gravar(FICHEIRO_ESCOLHAS, dados)
    recarregar()


def guardar_atribuicao() -> None:
    """Guarda a foto ilustrativa de cada local, para não mudar sozinha mais tarde
    (ex.: quando se troca a foto de outro local)."""
    dados = _escolhas()
    escolhidas = {str(i): f["url"] for i, f in sorted(_atribuicao().items())}
    if escolhidas != dados["escolhidas"]:
        _gravar_escolhas({**dados, "escolhidas": escolhidas})


def trocar_so_aqui(poi_id: int, url: str) -> None:
    """Tira esta foto SÓ deste local; o local recebe outra (a menos usada)."""
    dados = _escolhas()
    trocadas = {**dados["trocadas"]}
    trocadas[str(poi_id)] = trocadas.get(str(poi_id), []) + [url]
    escolhidas = {k: v for k, v in dados["escolhidas"].items() if k != str(poi_id)}
    _gravar_escolhas({"trocadas": trocadas, "escolhidas": escolhidas})
    guardar_atribuicao()


def nunca_usar(url: str) -> None:
    """Esta foto nunca mais é usada em lado nenhum (data/fotos_excluidas.json)."""
    lista = _ler(FICHEIRO_EXCLUIDAS, [])
    if url not in lista:
        _gravar(FICHEIRO_EXCLUIDAS, lista + [url])
    recarregar()
    guardar_atribuicao()


def repartir_de_novo(categoria: str) -> None:
    """Esquece as fotos ilustrativas escolhidas nesta categoria e reparte-as outra vez
    (útil depois de ir buscar mais fotos com 'python -m data.obter_fotos --mais')."""
    ids = {str(p["id"]) for p in _pois() if p["categoria"] == categoria}
    dados = _escolhas()
    escolhidas = {k: v for k, v in dados["escolhidas"].items() if k not in ids}
    _gravar_escolhas({**dados, "escolhidas": escolhidas})
    guardar_atribuicao()


def estado() -> tuple[list, dict]:
    """Cópia do que foi escolhido à mão (para o botão 'Desfazer')."""
    return list(_ler(FICHEIRO_EXCLUIDAS, [])), _escolhas()


def repor(copia: tuple[list, dict]) -> None:
    """Volta ao que estava na cópia feita por estado()."""
    excluidas, escolhas = copia
    _gravar(FICHEIRO_EXCLUIDAS, excluidas)
    _gravar_escolhas(escolhas)