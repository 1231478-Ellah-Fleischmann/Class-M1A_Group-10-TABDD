"""Vai buscar fotografias reais dos POIs à Wikipédia e à Wikimedia Commons.

Guarda só os endereços (URL) e os créditos em data/fotos.json: as imagens não
são descarregadas nem guardadas em nenhuma base de dados.
Correr a partir da raiz do repositório:
    python -m data.obter_fotos --rever              (sem internet: tira as fotos que não
                                                     correspondem ao nome do sítio)
    python -m data.obter_fotos --lugares-sem-foto   (volta a procurar só monumentos, museus,
                                                     igrejas, praias, parques, miradouros e
                                                     mercados sem foto; para sozinho aos 15 min)
"""

import html
import json
import math
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

FICHEIRO_POIS = Path("data/pois.json")
FICHEIRO_FOTOS = Path("data/fotos.json")
MAX_FOTOS = 4
LARGURA = 800
LIMITE_MINUTOS = 15
CABECALHO = {"User-Agent": "TABDD-projeto-academico/1.0 (trabalho universitario)"}
WIKIPEDIA = "https://pt.wikipedia.org/w/api.php"
COMMONS = "https://commons.wikimedia.org/w/api.php"

# Categorias de "lugares" (as que costumam ter fotos na Wikimedia)
LUGARES = {"museu", "monumento", "igreja", "praia", "parque", "miradouro", "mercado"}

LIGACAO = {"de", "da", "do", "das", "dos", "e", "a", "o", "as", "os", "na", "no", "em", "ao"}
# Palavras que não identificam um sítio (aparecem em muitos nomes)
GENERICAS = LIGACAO | {
    "restaurante", "cafe", "bar", "museu", "praia", "igreja", "parque", "mercado",
    "miradouro", "jardim", "castelo", "palacio", "mosteiro", "convento", "capela",
    "se", "torre", "ponte", "casa", "centro", "nacional", "municipal", "regional",
    "visita", "visitas", "guiada", "aula", "aulas", "passeio", "percurso", "atividade",
    "rota", "tour", "fluvial",
}


def _sem_acentos(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()


def _palavras(texto: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", _sem_acentos(texto)))


def _criterio(nome: str, cidade: str) -> tuple[set[str], bool]:
    """Palavras que o título de uma foto tem de ter para ser deste sítio.
    Normalmente: as palavras específicas do nome (basta metade).
    Se o nome só tiver palavras comuns + cidade (ex.: 'Sé do Porto'), exige-as todas."""
    especificas = {p for p in _palavras(nome) - GENERICAS - _palavras(cidade) if len(p) >= 3}
    if especificas:
        return especificas, False
    return {p for p in _palavras(nome) - LIGACAO if len(p) >= 2}, True


def _relevante(titulo: str, criterio: tuple[set[str], bool]) -> bool:
    palavras, todas = criterio
    if not palavras:
        return False
    comuns = palavras & _palavras(titulo)
    if todas:
        return comuns == palavras
    return len(comuns) >= max(1, round(len(palavras) / 2))


def _titulo_da_pagina(url: str) -> str:
    """'https://.../wiki/File:Torre_dos_Clerigos.jpg' -> 'Torre dos Clerigos.jpg'"""
    ultimo = urllib.parse.unquote(url.rsplit("/", 1)[-1])
    return ultimo.split(":", 1)[-1].replace("_", " ")


def _api(base: str, parametros: dict) -> dict:
    url = base + "?" + urllib.parse.urlencode({**parametros, "format": "json"})
    pedido = urllib.request.Request(url, headers=CABECALHO)
    for tentativa in range(5):
        try:
            with urllib.request.urlopen(pedido, timeout=20) as resposta:
                return json.load(resposta)
        except urllib.error.HTTPError as erro:
            if erro.code != 429:
                raise
            espera = 15 * (tentativa + 1)
            print(f"  a Wikimedia pediu para abrandar; a esperar {espera} s...")
            time.sleep(espera)
    raise RuntimeError("A Wikimedia continua a recusar pedidos (429).")


def _texto_limpo(valor: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", valor)).strip()[:80]


def _foto(pagina: dict) -> dict:
    info = pagina["imageinfo"][0]
    meta = info.get("extmetadata", {})
    return {
        "url": info.get("thumburl") or info["url"],
        "autor": _texto_limpo(meta.get("Artist", {}).get("value", "")) or "Autor desconhecido",
        "licenca": meta.get("LicenseShortName", {}).get("value", ""),
        "pagina": info.get("descriptionurl", ""),
    }


def foto_wikipedia(nome: str, cidade: str, criterio) -> dict | None:
    """Imagem principal do artigo da Wikipédia (só se o artigo E a foto forem do sítio)."""
    dados = _api(WIKIPEDIA, {"action": "query", "generator": "search",
                             "gsrsearch": f"{nome} {cidade}", "gsrlimit": 1,
                             "prop": "pageimages", "piprop": "name"})
    for artigo in dados.get("query", {}).get("pages", {}).values():
        if "pageimage" not in artigo or not _relevante(artigo["title"], criterio):
            continue
        if not _relevante(artigo["pageimage"].replace("_", " "), criterio):
            continue  # a foto principal do artigo é de outra coisa (ex.: um brasão)
        info = _api(WIKIPEDIA, {"action": "query", "titles": "File:" + artigo["pageimage"],
                                "prop": "imageinfo", "iiprop": "url|extmetadata",
                                "iiurlwidth": LARGURA})
        for ficheiro in info.get("query", {}).get("pages", {}).values():
            if "imageinfo" in ficheiro:
                return _foto(ficheiro)
    return None


def fotos_commons(nome: str, cidade: str, criterio) -> list[dict]:
    """Outras fotos do sítio na Wikimedia Commons."""
    dados = _api(COMMONS, {"action": "query", "generator": "search", "gsrnamespace": 6,
                           "gsrsearch": f"{nome} {cidade} filetype:bitmap", "gsrlimit": 10,
                           "prop": "imageinfo", "iiprop": "url|extmetadata",
                           "iiurlwidth": LARGURA})
    paginas = sorted(dados.get("query", {}).get("pages", {}).values(),
                     key=lambda p: p.get("index", 99))
    return [_foto(p) for p in paginas
            if "imageinfo" in p and _relevante(p["title"], criterio)]


def procurar(poi: dict) -> list[dict]:
    criterio = _criterio(poi["nome"], poi["cidade"])
    lista = []
    principal = foto_wikipedia(poi["nome"], poi["cidade"], criterio)
    if principal:
        lista.append(principal)
    for foto in fotos_commons(poi["nome"], poi["cidade"], criterio):
        if len(lista) >= MAX_FOTOS:
            break
        if foto["url"] not in {x["url"] for x in lista}:
            lista.append(foto)
    return lista

def _distancia(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distância em metros entre dois pontos (fórmula de Haversine)."""
    r = 6371000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def fotos_perto(poi: dict) -> list[dict]:
    """Fotos da Commons tiradas perto das coordenadas do POI (não depende do nome).
    Primeiro as que têm o nome do sítio no título; depois as mais próximas ('zona')."""
    raio = 40 if poi["categoria"] in ("restaurante", "café", "bar") else 150  # metros
    dados = _api(COMMONS, {"action": "query", "generator": "geosearch",
                           "ggscoord": f"{poi['latitude']}|{poi['longitude']}",
                           "ggsradius": raio, "ggsnamespace": 6, "ggslimit": 20,
                           "prop": "imageinfo|coordinates", "iiprop": "url|extmetadata|mime",
                           "iiurlwidth": LARGURA})
    criterio = _criterio(poi["nome"], poi["cidade"])
    candidatas = []
    for p in dados.get("query", {}).get("pages", {}).values():
        if "imageinfo" not in p or p["imageinfo"][0].get("mime") not in ("image/jpeg", "image/png"):
            continue  # ignorar desenhos, mapas, PDFs e vídeos
        c = (p.get("coordinates") or [{}])[0]
        dist = _distancia(poi["latitude"], poi["longitude"],
                          c.get("lat", poi["latitude"]), c.get("lon", poi["longitude"]))
        do_sitio = _relevante(p["title"], criterio)
        candidatas.append((not do_sitio, dist, p))
    candidatas.sort(key=lambda x: (x[0], x[1]))  # do sítio primeiro, depois mais perto

    fotos = []
    for fora_do_nome, _, p in candidatas[:MAX_FOTOS]:
        foto = _foto(p)
        foto["tipo"] = "zona" if fora_do_nome else "local"
        fotos.append(foto)
    return fotos


def perto(pois: list[dict], fotos: dict, limite_minutos: int = 20) -> None:
    """Procura por localização para todos os POIs ainda sem foto."""
    pendentes = [p for p in pois if not fotos.get(str(p["id"]))]
    print(f"{len(pendentes)} POIs sem foto. Limite: {limite_minutos} minutos.\n")
    inicio = time.time()
    for i, poi in enumerate(pendentes, start=1):
        if time.time() - inicio > limite_minutos * 60:
            print(f"\nLimite de {limite_minutos} minutos atingido; fica o que já foi encontrado.")
            break
        try:
            fotos[str(poi["id"])] = fotos_perto(poi)
        except Exception as erro:
            print(f"  erro em {poi['nome']}: {erro}")
            continue
        print(f"[{i}/{len(pendentes)}] {poi['nome']} ({poi['cidade']}): "
              f"{len(fotos[str(poi['id'])])} foto(s)")
        if i % 10 == 0:
            guardar(fotos)
        time.sleep(1)
    guardar(fotos)

def carregar(caminho: Path, vazio):
    if not caminho.exists():
        return vazio
    with open(caminho, encoding="utf-8") as f:
        return json.load(f)


def guardar(fotos: dict) -> None:
    with open(FICHEIRO_FOTOS, "w", encoding="utf-8") as f:
        json.dump(fotos, f, ensure_ascii=False, indent=1)


def rever(pois: list[dict], fotos: dict) -> None:
    """Sem internet: tira as fotos cujo nome de ficheiro não corresponde ao sítio."""
    retiradas = 0
    for poi in pois:
        chave = str(poi["id"])
        criterio = _criterio(poi["nome"], poi["cidade"])
        antes = fotos.get(chave, [])
        depois = [f for f in antes if _relevante(_titulo_da_pagina(f["pagina"]), criterio)]
        for f in antes:
            if f not in depois:
                print(f"  retirada: {poi['nome']} -> {_titulo_da_pagina(f['pagina'])}")
        retiradas += len(antes) - len(depois)
        fotos[chave] = depois
    guardar(fotos)
    print(f"\n{retiradas} fotos retiradas.")


def lugares_sem_foto(pois: list[dict], fotos: dict) -> None:
    """Volta a procurar só os lugares sem foto, com um limite de tempo."""
    pendentes = [p for p in pois if p["categoria"] in LUGARES and not fotos.get(str(p["id"]))]
    print(f"{len(pendentes)} lugares sem foto. Limite: {LIMITE_MINUTOS} minutos.\n")
    inicio = time.time()
    for i, poi in enumerate(pendentes, start=1):
        if time.time() - inicio > LIMITE_MINUTOS * 60:
            print(f"\nLimite de {LIMITE_MINUTOS} minutos atingido; fica o que já foi encontrado.")
            break
        try:
            fotos[str(poi["id"])] = procurar(poi)
        except Exception as erro:
            print(f"  erro em {poi['nome']}: {erro}")
            continue
        print(f"[{i}/{len(pendentes)}] {poi['nome']} ({poi['cidade']}): "
              f"{len(fotos[str(poi['id'])])} foto(s)")
        if i % 10 == 0:
            guardar(fotos)
        time.sleep(1)
    guardar(fotos)


def main() -> None:
    pois = carregar(FICHEIRO_POIS, [])
    fotos = carregar(FICHEIRO_FOTOS, {})
    if "--rever" in sys.argv:
        rever(pois, fotos)
    elif "--lugares-sem-foto" in sys.argv:
        lugares_sem_foto(pois, fotos)
    elif "--perto" in sys.argv:
        perto(pois, fotos)    
    else:
        print("Indica --rever ou --lugares-sem-foto (ver o topo do ficheiro).")
        return
    com_foto = sum(1 for p in pois if fotos.get(str(p["id"])))
    print(f"{com_foto} de {len(pois)} POIs com pelo menos uma foto.")


if __name__ == "__main__":
    main()