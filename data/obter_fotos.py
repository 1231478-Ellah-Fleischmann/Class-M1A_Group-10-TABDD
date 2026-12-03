"""Vai buscar fotografias reais dos POIs à Wikipédia e à Wikimedia Commons.

Guarda só os endereços (URL) e os créditos em data/fotos.json: as imagens não
são descarregadas nem guardadas em nenhuma base de dados.
Correr a partir da raiz do repositório:
    python -m data.obter_fotos --rever              (sem internet: tira as fotos que não
                                                     correspondem ao nome do sítio)
    python -m data.obter_fotos --lugares-sem-foto   (volta a procurar só monumentos, museus,
                                                     igrejas, praias, parques, miradouros e
                                                     mercados sem foto; para sozinho aos 15 min)
    python -m data.obter_fotos --principais         (põe primeiro a foto principal do artigo
                                                     da Wikipédia; pode ser repetido)
    python -m data.obter_fotos --ilustrativas       (fotos ilustrativas por tema e categoria)                                                 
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

# ---------- foto principal da Wikipédia + fotos ilustrativas ----------

FICHEIRO_ILUSTRATIVAS = Path("data/fotos_ilustrativas.json")

# Artigos da Wikipédia que não são do sítio, apesar de o nome bater certo (vistos à mão):
# 7 Praia de Matosinhos, 14 Torre de Belém, 412 Gulbenkian, 419 Jardim da Estrela,
# 464 Parque de São Roque, 471 Praia dos Ingleses, 472 Praia da Luz (Porto), 475 Mercado de Santa Catarina
WIKIPEDIA_ERRADA = {7, 14, 412, 419, 464, 471, 472, 475}


def _e_fotografia(foto: dict) -> bool:
    """Só fotografias: nada de mapas, logótipos, bandeiras ou brasões (normalmente .svg/.png)."""
    titulo = _sem_acentos(_titulo_da_pagina(foto["pagina"]))
    proibidas = ("logo", "mapa", "map", "localizacao", "bandeira", "brasao", "coat of arms")
    return titulo.endswith((".jpg", ".jpeg")) and not any(p in titulo for p in proibidas)

# Sítios sem foto própria (ex.: um passeio de barco) recebem uma foto ILUSTRATIVA do tema.
# Cada tema: palavras do nome do POI (sem acentos) e a pesquisa na Wikimedia Commons.
# Ganha o primeiro tema com uma palavra em comum com o nome; senão, a foto da categoria.
TEMAS = [
    ("moliceiro", ["moliceiro"], "Moliceiro boat Aveiro"),
    ("rabelo", ["pontes", "rabelo"], "Rabelo boats Douro Porto"),
    ("vela", ["vela", "veleiro"], "Sailboat Tagus Lisbon"),
    ("golfinhos", ["golfinhos"], "Dolphins jumping sea"),
    ("caiaque", ["caiaque", "kayak", "canoa"], "Sea kayaking"),
    ("paddle", ["paddle"], "Stand up paddle board"),
    ("surf", ["surf"], "Surfing wave Ericeira"),
    ("barco", ["barco", "ferry", "cruzeiro", "maritimo", "travessia"], "Boat trip Ria Formosa"),
    ("balao", ["balao"], "Hot air balloon"),
    ("eletrico", ["eletrico"], "Tram Lisbon"),
    ("funicular", ["funicular", "elevador", "teleferico"], "Funicular Portugal"),
    ("tuk-tuk", ["tuk"], "Tuk-tuk Lisbon street"),
    ("bicicleta", ["bicicleta", "bicicletas", "buga", "ecopista"], "Cycling path Portugal"),
    ("vinho", ["vinho", "vinhos", "adega", "wine"], "Wine tasting Portugal"),
    ("fado", ["fado"], "Fado singer Lisbon"),
    ("arte urbana", ["street", "urbana"], "Street art mural Lisbon"),
    ("azulejos", ["azulejos"], "Azulejos Porto"),
    ("culinaria", ["culinaria", "workshop"], "Portuguese cooking"),
    ("pastelaria", ["ovos", "docaria", "confeitaria", "pastelaria", "pasteis", "queijadas",
                    "padaria"], "Pastel de nata"),
    ("gelado", ["gelataria"], "Gelato shop display"),
    ("ceramica", ["ceramica", "atelier"], "Portuguese ceramics"),
    ("aves", ["aves"], "Flamingos Ria Formosa"),
    ("estrelas", ["estrelas"], "Milky Way night sky"),
    ("caminhada", ["pedestre", "trilho", "caminhada", "percurso", "rota"], "Hiking trail Portugal"),
    ("teatro", ["teatro", "cultural", "concerto"], "Theatre auditorium red seats"),
    ("bacalhau", ["bacalhau"], "Bacalhau dish"),
    ("peixe", ["marisqueira", "pescador", "batel", "peixe"], "Grilled sardines Portugal"),
    ("cocktails", ["cocktail", "lounge", "skybar", "rooftop"], "Cocktail bar"),
    ("pub", ["pub"], "Irish pub interior"),
    ("pizza", ["pizzeria", "pizza"], "Pizza margherita"),
]
TEMAS_CATEGORIA = {
    "restaurante": "Restaurant table Portuguese food",
    "café": "Espresso coffee cup café Portugal",
    "bar": "Bar Bairro Alto Lisbon night",
    "atividade": "Tourists guided tour Portugal",
    "museu": "Museum exhibition hall Portugal",
    "monumento": "Monument Portugal historic",
    "igreja": "Church interior Portugal",
    "praia": "Beach Algarve",
    "parque": "Jardim da Estrela Lisboa",
    "miradouro": "Miradouro Santa Luzia Lisboa",
    "mercado": "Mercado do Bolhão Porto",
}

def _candidatas(pesquisa: str, n: int = 8) -> list[dict]:
    """Até n fotos da Commons para a pesquisa: primeiro as 'Quality images'
    (fotos avaliadas pela comunidade), depois as outras."""
    vistas, lista = set(), []
    for filtro in (' incategory:"Quality_images"', ""):
        dados = _api(COMMONS, {"action": "query", "generator": "search", "gsrnamespace": 6,
                               "gsrsearch": f"{pesquisa} filetype:bitmap{filtro}",
                               "gsrlimit": 10, "prop": "imageinfo",
                               "iiprop": "url|extmetadata|mime", "iiurlwidth": LARGURA})
        paginas = sorted(dados.get("query", {}).get("pages", {}).values(),
                         key=lambda p: p.get("index", 99))
        for p in paginas:
            if ("imageinfo" in p and p["title"] not in vistas
                    and p["imageinfo"][0].get("mime") in ("image/jpeg", "image/png")):
                vistas.add(p["title"])
                lista.append(_foto(p))
    return lista[:n]


def foto_ilustrativa(pesquisa: str) -> dict | None:
    """A primeira candidata (de preferência uma 'Quality image')."""
    fotos = _candidatas(pesquisa, 1)
    return fotos[0] if fotos else None


def _pesquisa_do_tema(nome: str) -> str | None:
    for tema, _, pesquisa in TEMAS:
        if tema == nome:
            return pesquisa
    return TEMAS_CATEGORIA.get(nome)


def candidatas(nomes: list[str]) -> None:
    """Mostra até 8 fotos possíveis para cada tema (ou categoria), numeradas."""
    for nome in nomes:
        pesquisa = _pesquisa_do_tema(nome)
        if not pesquisa:
            print(f"\nTema desconhecido: {nome}")
            continue
        print(f"\n{nome} ({pesquisa}):")
        for i, foto in enumerate(_candidatas(pesquisa), start=1):
            print(f"  {i}. {_titulo_da_pagina(foto['pagina'])}")
        time.sleep(0.5)


def usar(nome: str, numero: int) -> None:
    """Escolhe a candidata número 'numero' para o tema e grava em fotos_ilustrativas.json."""
    pesquisa = _pesquisa_do_tema(nome)
    if not pesquisa:
        print(f"Tema desconhecido: {nome}")
        return
    foto = _candidatas(pesquisa)[numero - 1]
    dados = carregar(FICHEIRO_ILUSTRATIVAS, {"temas": [], "categorias": {}})
    if nome in TEMAS_CATEGORIA:
        dados["categorias"][nome] = foto
    else:
        for tema in dados["temas"]:
            if tema["tema"] == nome:
                tema["foto"] = foto
    with open(FICHEIRO_ILUSTRATIVAS, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)
    print(f"{nome}: {_titulo_da_pagina(foto['pagina'])}")


def ilustrativas() -> None:
    """Vai buscar uma foto por tema e por categoria e grava data/fotos_ilustrativas.json."""
    resultado = {"temas": [], "categorias": {}}
    for tema, palavras, pesquisa in TEMAS:
        foto = foto_ilustrativa(pesquisa)
        resultado["temas"].append({"tema": tema, "palavras": palavras, "foto": foto})
        print(f"  tema {tema}: {_titulo_da_pagina(foto['pagina']) if foto else 'SEM FOTO'}")
        time.sleep(0.5)
    for categoria, pesquisa in TEMAS_CATEGORIA.items():
        foto = foto_ilustrativa(pesquisa)
        resultado["categorias"][categoria] = foto
        print(f"  categoria {categoria}: {_titulo_da_pagina(foto['pagina']) if foto else 'SEM FOTO'}")
        time.sleep(0.5)
    with open(FICHEIRO_ILUSTRATIVAS, "w", encoding="utf-8") as f:
        json.dump(resultado, f, ensure_ascii=False, indent=1)
    print(f"\nGravado em {FICHEIRO_ILUSTRATIVAS}.")


def principais(pois: list[dict], fotos: dict) -> None:
    """Põe em primeiro lugar a imagem principal do artigo da Wikipédia de cada sítio
    (escolhida pelos editores, por isso quase sempre mostra o próprio sítio).
    As outras fotos (e as dos arredores) ficam. Pode ser interrompido e repetido."""
    pendentes = [p for p in pois if p["id"] not in WIKIPEDIA_ERRADA
                 and not any(f.get("tipo") == "wikipedia" for f in fotos.get(str(p["id"]), []))]
    print(f"{len(pendentes)} POIs por procurar na Wikipédia.\n")
    for i, poi in enumerate(pendentes, start=1):
        criterio = _criterio(poi["nome"], poi["cidade"])
        if poi["categoria"] not in LUGARES:
            # Restaurantes, cafés, bares e atividades: o artigo tem de ter TODAS as palavras
            # do nome (ex.: 'Café do Teatro' não pode ficar com a foto de um teatro).
            criterio = ({w for w in _palavras(poi["nome"]) - LIGACAO - _palavras(poi["cidade"])
                         if len(w) >= 3}, True)
        try:
            principal = foto_wikipedia(poi["nome"], poi["cidade"], criterio)
        except Exception as erro:
            print(f"  erro em {poi['nome']}: {erro}")
            continue
        if principal and not _e_fotografia(principal):
            principal = None
        if principal:
            outras = [f for f in fotos.get(str(poi["id"]), []) if f["url"] != principal["url"]]
            fotos[str(poi["id"])] = [{**principal, "tipo": "wikipedia"}] + outras
        print(f"[{i}/{len(pendentes)}] {poi['nome']} ({poi['cidade']}): "
              f"{'foto da Wikipédia' if principal else '-'}")
        if i % 25 == 0:
            guardar(fotos)
        time.sleep(0.5)
    guardar(fotos)

# Várias fotos ilustrativas por categoria e para os temas mais comuns, para dois locais
# parecidos (ex.: dois restaurantes) não ficarem com a mesma foto.
# Cada pesquisa dá até 2 fotos (de preferência 'Quality images'). As que não prestarem
# tiram-se na página "Rever fotos" (streamlit run app/ui/rever_fotos.py).
VARIEDADE = {
    "restaurante": [
        "Bacalhau à Brás", "Bacalhau com natas", "Bacalhau à Gomes de Sá", "Pastéis de bacalhau",
        "Grilled sardines Portugal", "Cataplana", "Francesinha", "Caldo verde",
        "Arroz de marisco", "Arroz de pato", "Polvo à lagareiro", "Cozido à portuguesa",
        "Leitão da Bairrada", "Bifana", "Prego no pão", "Carne de porco à alentejana",
        "Açorda", "Feijoada portuguesa", "Tripas à moda do Porto", "Chanfana",
        "Amêijoas à Bulhão Pato", "Lulas grelhadas", "Dourada grelhada", "Espetada madeirense",
        "Bitoque", "Frango piri-piri", "Peixinhos da horta", "Migas alentejanas",
        "Queijo da Serra", "Presunto", "Chouriço assado", "Arroz doce", "Pudim flan",
        "Tasca Lisboa", "Restaurant terrace Portugal", "Portuguese restaurant interior",
        "Grilled fish Portugal", "Seafood platter Portugal", "Portuguese wine dinner",
        "Petiscos",
    ],
    "café": [
        "Pastel de nata", "Bica espresso", "Galão café", "Bola de Berlim",
        "Queijadas de Sintra", "Travesseiros de Sintra", "Ovos moles", "Pão de ló",
        "Bolo de arroz", "Pastel de Tentúgal", "Torta de Azeitão", "Bolo rei", "Pão de Deus",
        "Tosta mista", "Croissant coffee", "Cappuccino cup", "Pastelaria Portugal",
        "Café esplanada Lisboa", "Coffee shop interior", "Pastéis de feijão",
        "Coffee beans", "Cake display bakery",
    ],
    "bar": [
        "Ginjinha", "Port wine glass", "Vinho verde glass", "Cocktail glass", "Mojito",
        "Caipirinha", "Gin tonic", "Sangria", "Craft beer glass", "Beer glass bar",
        "Wine bar", "Rooftop bar Lisbon", "Bar counter", "Bartender cocktail",
        "Whisky glass", "Licor Beirão", "Cocktail bar interior", "Beer tap", "Wine glasses",
        "Bairro Alto night",
    ],
    "atividade": ["Tourists Lisbon street", "Walking tour Porto", "Tour group Sintra",
                  "Alfama Lisbon street", "Tourists Porto Ribeira", "Sightseeing Portugal",
                  "Guided tour group", "Tourists walking old town"],
    "miradouro": ["Miradouro Lisboa", "View of Porto from Gaia", "Viewpoint Sintra",
                  "Coimbra view", "Algarve cliffs viewpoint", "Miradouro Portugal",
                  "Viewpoint Braga", "View Guimarães", "Évora view",
                  "Viewpoint over city rooftops", "Panoramic view river valley",
                  "Scenic overlook coast", "Viewpoint hill town Portugal"],
    "parque": ["Jardim Lisboa", "Jardim Porto", "Garden Sintra", "Park Coimbra", "Jardim Braga",
               "Jardim público Portugal", "Garden fountain Portugal",
               "Public garden flowers", "Park bench trees", "Botanical garden greenhouse",
               "Garden pond park"],
    "museu": ["Museu Lisboa interior", "Museum gallery Porto", "Azulejo museum",
              "Museum Coimbra", "Museu Portugal exhibition", "Museum hall Portugal",
              "Museum interior gallery", "Art museum visitors", "Exhibition hall museum",
              "Museum sculptures hall"],
    "mercado": ["Mercado Portugal fruit", "Fish market Portugal", "Mercado do Bolhão",
                "Mercado da Ribeira", "Mercado municipal Portugal", "Vegetable market Portugal",
                "Fruit market stall", "Fish stall market", "Farmers market vegetables",
                "Market hall interior"],
    "praia": ["Praia Algarve", "Beach Portugal", "Praia Sintra", "Praia Portugal sand"],
    "monumento": ["Castelo Portugal", "Monumento Lisboa", "Portuguese palace",
                  "Old stone bridge", "Medieval town walls", "Historic manor house Portugal",
                  "Statue monument square"],
    "igreja": ["Igreja Portugal", "Church Porto azulejos", "Church interior Portugal"],
}
TEMAS_EXTRA = {
    "barco": ["Ria Formosa boat", "Ria de Aveiro boat", "Mondego river boat Coimbra",
              "Lima river boat", "Ponta da Piedade boat trip"],
    "caminhada": ["Hiking Sintra", "Rota Vicentina trail", "Old town street Braga",
                  "Évora street", "Guimarães medieval street", "Hiking trail forest",
                  "Coastal path Portugal", "Footpath countryside", "Dunes boardwalk"],
    "bicicleta": ["Cycling Lisbon riverside", "Bicycle Aveiro", "Ecopista Portugal"],
    "culinaria": ["Cooking class", "Portuguese kitchen cooking", "Cooking workshop",
                  "Chef cooking kitchen"],
    "teatro": ["Teatro Portugal interior", "Concert hall Portugal"],
    "vinho": ["Wine cellar Portugal", "Vineyard Alentejo"],
    "eletrico": ["Tram Porto", "Tram Sintra"],
    "caiaque": ["Kayak Portugal", "Kayaking river", "Kayak sea caves", "Canoe river"],
    "paddle": ["Stand up paddle Portugal", "Paddle boarding sea", "Stand up paddle lagoon"],
    "surf": ["Surfing Portugal", "Surfer wave", "Surf school beach", "Surfboards beach"],
    "vela": ["Sailing boat Portugal", "Sailboat sea", "Sailing regatta"],
    "arte urbana": ["Street art Porto", "Graffiti mural Portugal", "Street art Lisbon"],
    "azulejos": ["Azulejos Lisboa", "Azulejo facade", "Portuguese tiles"],
}


def _juntar(pesquisas: list[str], ja: list[dict], n: int = 2) -> list[dict]:
    """Junta até n fotos de cada pesquisa à lista 'ja', sem repetir, alternando as pesquisas
    (1.ª foto de cada pesquisa, depois a 2.ª de cada…), para fotos seguidas serem diferentes."""
    por_pesquisa = []
    for pesquisa in pesquisas:
        por_pesquisa.append(_candidatas(pesquisa, n))
        time.sleep(0.5)
    lista = list(ja)
    for ronda in range(n):
        for fotos in por_pesquisa:
            if ronda < len(fotos) and fotos[ronda]["url"] not in {f["url"] for f in lista}:
                lista.append(fotos[ronda])
    return lista


def variedade() -> None:
    """Preenche as listas de fotos por categoria e dos temas comuns em fotos_ilustrativas.json
    e mostra-as numeradas (para tirar as más com --tirar)."""
    dados = carregar(FICHEIRO_ILUSTRATIVAS, {"temas": [], "categorias": {}})
    dados["variedade"] = {}
    for categoria, pesquisas in VARIEDADE.items():
        dados["variedade"][categoria] = _juntar(pesquisas, [])
    for tema in dados["temas"]:
        if tema["tema"] in TEMAS_EXTRA:
            tema["fotos"] = _juntar(TEMAS_EXTRA[tema["tema"]], [tema["foto"]] if tema.get("foto") else [])
    with open(FICHEIRO_ILUSTRATIVAS, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)
    mostrar_variedade()

def mais(n: int, nomes: list[str]) -> None:
    """Junta MAIS fotos (até n por pesquisa) às listas destas categorias ou temas, sem tirar
    as que já lá estão. Grava depois de cada lista (se parar a meio, não se perde nada)."""
    dados = carregar(FICHEIRO_ILUSTRATIVAS, {"temas": [], "categorias": {}})
    dados.setdefault("variedade", {})
    for nome in nomes:
        tema = next((t for t in dados["temas"] if t["tema"] == nome), None)
        if nome in VARIEDADE:
            antes = dados["variedade"].get(nome, [])
            dados["variedade"][nome] = depois = _juntar(VARIEDADE[nome], antes, n)
        elif tema is not None and nome in TEMAS_EXTRA:
            antes = tema.get("fotos") or ([tema["foto"]] if tema.get("foto") else [])
            tema["fotos"] = depois = _juntar(TEMAS_EXTRA[nome], antes, n)
        else:
            print(f"Não sei o que procurar para: {nome}")
            continue
        with open(FICHEIRO_ILUSTRATIVAS, "w", encoding="utf-8") as f:
            json.dump(dados, f, ensure_ascii=False, indent=1)
        print(f"{nome}: {len(antes)} -> {len(depois)} fotos")


def _lista(dados: dict, nome: str) -> list[dict] | None:
    """A lista de fotos de uma categoria ou de um tema (a mesma lista do ficheiro)."""
    if nome in dados.get("variedade", {}):
        return dados["variedade"][nome]
    for tema in dados["temas"]:
        if tema["tema"] == nome and "fotos" in tema:
            return tema["fotos"]
    return None


def mostrar_variedade() -> None:
    dados = carregar(FICHEIRO_ILUSTRATIVAS, {"temas": [], "categorias": {}})
    nomes = list(dados.get("variedade", {})) + [t["tema"] for t in dados["temas"] if "fotos" in t]
    for nome in nomes:
        print(f"\n{nome}:")
        for i, foto in enumerate(_lista(dados, nome), start=1):
            print(f"  {i}. {_titulo_da_pagina(foto['pagina'])}")


def tirar(nome: str, numeros: list[int]) -> None:
    """Tira da lista de uma categoria ou tema as fotos com estes números."""
    dados = carregar(FICHEIRO_ILUSTRATIVAS, {"temas": [], "categorias": {}})
    lista = _lista(dados, nome)
    if lista is None:
        print(f"Não há lista para: {nome}")
        return
    ficam = [f for i, f in enumerate(lista, start=1) if i not in numeros]
    lista[:] = ficam
    with open(FICHEIRO_ILUSTRATIVAS, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)
    print(f"{nome}: ficaram {len(ficam)} fotos.")

def main() -> None:
    pois = carregar(FICHEIRO_POIS, [])
    fotos = carregar(FICHEIRO_FOTOS, {})
    if "--rever" in sys.argv:
        rever(pois, fotos)
    elif "--lugares-sem-foto" in sys.argv:
        lugares_sem_foto(pois, fotos)
    elif "--perto" in sys.argv:
        perto(pois, fotos)
    elif "--principais" in sys.argv:
        principais(pois, fotos)
    elif "--ilustrativas" in sys.argv:
        ilustrativas()
        return  
    elif "--candidatas" in sys.argv:
        candidatas(sys.argv[sys.argv.index("--candidatas") + 1:])
        return
    elif "--usar" in sys.argv:
        i = sys.argv.index("--usar")
        usar(sys.argv[i + 1], int(sys.argv[i + 2]))
        return
    elif "--variedade" in sys.argv:
        variedade()
        return
    elif "--mais" in sys.argv:
        i = sys.argv.index("--mais")
        mais(int(sys.argv[i + 1]), sys.argv[i + 2:])
        return
    elif "--tirar" in sys.argv:
        i = sys.argv.index("--tirar")
        tirar(sys.argv[i + 1], [int(n) for n in sys.argv[i + 2:]])
        return  
    else:
        print("Indica --rever ou --lugares-sem-foto (ver o topo do ficheiro).")
        return
    com_foto = sum(1 for p in pois if fotos.get(str(p["id"])))
    print(f"{com_foto} de {len(pois)} POIs com pelo menos uma foto.")


if __name__ == "__main__":
    main()