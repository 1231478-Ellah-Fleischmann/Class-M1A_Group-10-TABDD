"""Aspeto da app: cores e ícones das categorias, estilos (CSS), fotografias e
peças de HTML reutilizadas (capa, cabeçalhos, cartões, chips, números)."""

from html import escape

import streamlit as st

from app.services.fotos_service import foto_principal, fotos_arredores, fotos_do_sitio

# Cores da app (a principal é a mesma do primaryColor em .streamlit/config.toml)
COR_PRINCIPAL = "#0E6E7E"
COR_ESCURA = "#0F3C47"

# Uma cor (vermelho, verde, azul) por categoria (mapa, legenda e cartões)
CORES = {
    "restaurante": (230, 57, 70),
    "café": (150, 90, 50),
    "bar": (142, 68, 173),
    "museu": (41, 128, 185),
    "praia": (230, 170, 0),
    "miradouro": (22, 160, 133),
    "igreja": (110, 120, 130),
    "monumento": (211, 84, 0),
    "parque": (39, 174, 96),
    "mercado": (255, 110, 70),
    "atividade": (232, 67, 147),
}
COR_OUTRA = (100, 100, 100)

# Ícone de cada categoria (Font Awesome). São os mesmos no mapa, na legenda e nos cartões.
ICONES = {
    "restaurante": "fa-utensils",
    "café": "fa-mug-hot",
    "bar": "fa-martini-glass",
    "museu": "fa-building-columns",
    "praia": "fa-umbrella-beach",
    "miradouro": "fa-binoculars",
    "igreja": "fa-church",
    "monumento": "fa-monument",
    "parque": "fa-tree",
    "mercado": "fa-store",
    "atividade": "fa-person-hiking",
}
ICONE_OUTRO = "fa-location-dot"

# Folha de estilos da Font Awesome (a mesma versão que o Folium usa no mapa)
FONT_AWESOME = "https://cdn.jsdelivr.net/npm/@fortawesome/fontawesome-free@6.2.0/css/all.min.css"
# Letra dos títulos grandes (a mesma do headingFont em .streamlit/config.toml)
LETRA_TITULOS = "https://fonts.googleapis.com/css2?family=DM+Serif+Display&display=swap"

# Etiquetas HTML escritas em 2 partes
# (o chat onde recebi este código não aceita escrevê-las inteiras)
IMG = "im" + "g"
SRC = "sr" + "c"
ESTILO = "sty" + "le"

CSS = """
@import url('FONT_AWESOME');
@import url('LETRA_TITULOS');

/* ----- página ----- */
.block-container { padding-top: 1.6rem; max-width: 1320px; }
h1, h2, h3 { letter-spacing: -0.01em; }
[data-testid="stMain"] [data-testid="stCaptionContainer"] { color: #5B6B75; }

/* ----- barra lateral: menu das páginas ----- */
[data-testid="stSidebar"] [role="radiogroup"] { width: 100%; }
[data-testid="stSidebar"] [data-testid="stRadioOption"] {
    width: 100%; box-sizing: border-box; padding: 0.55rem 0.75rem;
    border-radius: 0.6rem; margin-bottom: 2px;
}
[data-testid="stSidebar"] [data-testid="stRadioOption"] > div > div:not([data-testid]) {
    display: none;   /* esconde a bolinha do botão de opção */
}
[data-testid="stSidebar"] [data-testid="stRadioOption"]:hover { background: rgba(255,255,255,.07); }
[data-testid="stSidebar"] [data-testid="stRadioOption"][data-selected="true"] {
    background: rgba(92,200,211,.20); font-weight: 600;
}
.marca { display: flex; align-items: center; gap: 0.7rem; margin: 0.2rem 0 1.2rem; }
.marca-icone {
    width: 42px; height: 42px; border-radius: 12px; display: flex; align-items: center;
    justify-content: center; font-size: 20px; color: white;
    background: linear-gradient(135deg, #5CC8D3, COR_PRINCIPAL);
}
.marca-nome { font-family: 'DM Serif Display', serif; font-size: 1.25rem; line-height: 1.1; }
.marca-sub { font-size: 0.8rem; opacity: .7; }
.conta { display: flex; align-items: center; gap: 0.7rem; padding: 0.7rem;
         border-radius: 12px; background: rgba(255,255,255,.07); margin-bottom: 0.6rem; }
.conta-email { font-size: 0.78rem; opacity: .7; overflow: hidden; text-overflow: ellipsis; }

/* ----- avatar (iniciais do nome) ----- */
.avatar { flex: none; border-radius: 50%; display: flex; align-items: center;
          justify-content: center; color: white; font-weight: 700;
          background: linear-gradient(135deg, #5CC8D3, COR_PRINCIPAL); }

/* ----- capa (foto grande com o título por cima) ----- */
.capa { position: relative; border-radius: 22px; overflow: hidden; display: flex;
        align-items: flex-end; background-size: cover; background-position: center; }
.capa-texto { position: relative; padding: 2.2rem 2.4rem; color: white; max-width: 720px; }
.capa-texto h1 { font-family: 'DM Serif Display', serif; font-weight: 400; color: white;
                 font-size: 3.4rem; line-height: 1.02; margin: 0 0 .5rem; padding: 0; }
.capa-texto p { font-size: 1.05rem; opacity: .92; margin: 0; }
.capa-pesquisa .capa-texto { padding-bottom: 5.5rem; }   /* espaço para a caixa de pesquisa */
.capa-credito { position: absolute; right: 14px; top: 10px; font-size: 11px;
                color: rgba(255,255,255,.75); }

/* ----- cabeçalho das outras páginas (faixa azul-petróleo) ----- */
.cabecalho { border-radius: 20px; padding: 1.6rem 2rem; color: white; margin-bottom: 1rem;
             display: flex; align-items: center; gap: 1.2rem;
             background: linear-gradient(120deg, COR_ESCURA, COR_PRINCIPAL); }
.cabecalho-icone { width: 58px; height: 58px; border-radius: 16px; display: flex; flex: none;
                   align-items: center; justify-content: center; font-size: 26px;
                   background: rgba(255,255,255,.14); }
.cabecalho h1 { font-family: 'DM Serif Display', serif; font-weight: 400; color: white;
                font-size: 2.4rem; margin: 0; padding: 0; line-height: 1.1; }
.cabecalho p { margin: .2rem 0 0; opacity: .85; }

/* ----- caixa de pesquisa por cima da capa ----- */
.st-key-caixa-pesquisa {
    margin-top: -64px; position: relative; z-index: 2; background: white;
    border-radius: 18px; padding: 1.1rem 1.3rem 0.3rem;
    box-shadow: 0 12px 32px rgba(16,42,52,.14);
    width: 92% !important; margin-left: 4%;
}

/* ----- títulos das secções ----- */
.seccao { display: flex; align-items: baseline; justify-content: space-between;
          margin: 1.6rem 0 .6rem; }
.seccao-titulo { font-family: 'DM Serif Display', serif; font-size: 1.75rem; color: #1E2A32; }
.seccao span { color: #5B6B75; font-size: .9rem; }

/* ----- cartões (st.container com key a começar por "cartao") ----- */
[class*="st-key-cartao"] {
    background: white; border: 1px solid #DCE6EA !important; border-radius: 16px !important;
    box-shadow: 0 1px 2px rgba(16,42,52,.04), 0 4px 14px rgba(16,42,52,.05);
    transition: box-shadow .15s ease, transform .15s ease;
}
[class*="st-key-cartao"]:hover {
    box-shadow: 0 2px 4px rgba(16,42,52,.06), 0 12px 28px rgba(16,42,52,.12);
    transform: translateY(-2px);
}
.poi-nome { font-weight: 650; font-size: 1.08rem; line-height: 1.25; margin: 6px 0 2px;
            color: #1E2A32; }
.poi-meta { color: #5B6B75; font-size: .86rem; }
.poi-morada { color: #33434C; font-size: .86rem; margin-top: 6px; }

/* ----- elementos clicáveis: o botão fica invisível por cima do bloco todo ----- */
[class*="st-key-clicavel"] { position: relative; }
[class*="st-key-clicavel"] [data-testid="stElementContainer"]:has([data-testid="stButton"]) {
    position: absolute; inset: 0; z-index: 3; margin: 0; width: 100% !important;
}
[class*="st-key-clicavel"] [data-testid="stButton"],
[class*="st-key-clicavel"] [data-testid="stButton"] button {
    width: 100% !important; height: 100%; opacity: 0; cursor: pointer;
}

/* ----- mosaico das categorias ----- */
.mosaico { background: white; border: 1px solid #DCE6EA; border-radius: 16px;
           padding: 14px 6px 12px; margin-bottom: 10px; text-align: center;
           transition: all .15s ease; }
[class*="st-key-clicavel-cat"]:hover .mosaico {
    border-color: COR_PRINCIPAL; box-shadow: 0 8px 20px rgba(16,42,52,.10);
    transform: translateY(-2px);
}
.mosaico-icone { width: 46px; height: 46px; border-radius: 50%; margin: 0 auto 8px;
                 display: flex; align-items: center; justify-content: center; }
.mosaico-nome { font-size: .85rem; font-weight: 600; color: #33434C; }

/* ----- destaques (foto com o nome por cima) ----- */
.destaque { position: relative; height: 230px; border-radius: 18px; overflow: hidden;
            background-size: cover; background-position: center; transition: transform .2s ease; }
[class*="st-key-clicavel-dest"]:hover .destaque { transform: scale(1.02); }
.destaque-texto { position: absolute; left: 0; right: 0; bottom: 0; padding: 14px 16px;
                  color: white;
                  background: linear-gradient(to top, rgba(0,0,0,.72), rgba(0,0,0,0)); }
.destaque-nome { font-weight: 700; font-size: 1.05rem; line-height: 1.2; }
.destaque-meta { font-size: .8rem; opacity: .85; }

/* ----- números (perfil) ----- */
.numeros { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; }
.numero { background: white; border: 1px solid #DCE6EA; border-radius: 16px; padding: 14px 16px; }
.numero-icone { color: COR_PRINCIPAL; font-size: 18px; }
.numero-valor { font-family: 'DM Serif Display', serif; font-size: 1.8rem; line-height: 1.1;
                margin-top: 4px; color: #1E2A32; overflow-wrap: anywhere; }
.numero-rotulo { color: #5B6B75; font-size: .82rem; }
.perfil { display: flex; align-items: center; gap: 1rem; }
.perfil-nome { font-family: 'DM Serif Display', serif; font-size: 2rem; line-height: 1.1; }
.perfil-dados { color: #5B6B75; font-size: .9rem; }

/* ----- chips (categoria e legenda) ----- */
.legenda { display: flex; flex-wrap: wrap; gap: 6px; margin: 2px 0 10px; }
.chip {
    display: inline-flex; align-items: center; gap: 6px; padding: 3px 10px 3px 3px;
    border-radius: 999px; background: white; border: 1px solid #DCE6EA;
    font-size: 0.8rem; color: #33434C; white-space: nowrap;
}
.chip-icone {
    width: 20px; height: 20px; border-radius: 50%; display: inline-flex;
    align-items: center; justify-content: center; color: white; font-size: 10px;
}

/* ----- avaliações ----- */
.estrelas { color: #F5A623; letter-spacing: 1px; white-space: nowrap; }
.media { display: flex; align-items: center; gap: 1rem; background: white;
         border: 1px solid #DCE6EA; border-radius: 16px; padding: 14px 18px; margin-bottom: 12px; }
.media-valor { font-family: 'DM Serif Display', serif; font-size: 2.8rem; line-height: 1;
               color: #1E2A32; }
.media-texto { color: #5B6B75; font-size: .85rem; margin-top: 4px; }
.comentario { background: white; border: 1px solid #DCE6EA; border-radius: 16px;
              padding: 14px 16px; margin-bottom: 10px; }
.comentario-topo { display: flex; align-items: center; gap: .7rem; margin-bottom: 6px; }
.comentario-nome { font-weight: 600; font-size: .92rem; color: #1E2A32; }
.comentario-data { color: #5B6B75; font-size: .78rem; }
.comentario-texto { color: #33434C; font-size: .92rem; line-height: 1.5; }

/* ----- distância (perto daqui) ----- */
.distancia { display: inline-flex; align-items: center; gap: 5px; font-size: .78rem;
             font-weight: 600; color: COR_PRINCIPAL; background: rgba(14,110,126,.08);
             padding: 2px 9px; border-radius: 999px; margin-left: 6px; }


/* deixar a caixa dos pontos sair para fora do mapa, em vez de ficar cortada */
.stDeckGlJsonChart div { overflow: visible !important; }
"""


def carregar_estilos() -> None:
    """Estilos da app. Chamar uma vez, no início da página."""
    css = (CSS.replace("FONT_AWESOME", FONT_AWESOME).replace("LETRA_TITULOS", LETRA_TITULOS)
           .replace("COR_PRINCIPAL", COR_PRINCIPAL).replace("COR_ESCURA", COR_ESCURA))
    st.markdown(f"<{ESTILO}>{css}</{ESTILO}>", unsafe_allow_html=True)


def html(codigo: str) -> None:
    """Mostra um bocado de HTML."""
    st.markdown(codigo, unsafe_allow_html=True)


# ---------- cores e ícones ----------

def cor_css(categoria: str, opacidade: float = 1) -> str:
    """Cor da categoria em CSS, ex.: rgba(230,57,70,1)."""
    r, g, b = CORES.get(categoria, COR_OUTRA)
    return f"rgba({r},{g},{b},{opacidade})"


def icone(categoria: str, tamanho: int = 14, cor: str = "white") -> str:
    """Ícone da categoria (HTML)."""
    classe = ICONES.get(categoria, ICONE_OUTRO)
    return f'<i class="fa-solid {classe}" style="font-size:{tamanho}px;color:{cor}"></i>'


def chip_categoria(categoria: str) -> str:
    """Chip com o ícone e o nome da categoria (HTML)."""
    return (f'<span class="chip"><span class="chip-icone" style="background:{cor_css(categoria)}">'
            f'{icone(categoria, 10)}</span>{escape(categoria)}</span>')


def legenda(categorias: list[str]) -> None:
    """Legenda das categorias: um chip por categoria."""
    chips = "".join(chip_categoria(c) for c in sorted(set(categorias)))
    html(f'<div class="legenda">{chips}</div>')


# ---------- barra lateral ----------

def marca() -> str:
    """Logótipo e nome da app, para o topo da barra lateral (HTML)."""
    return ('<div class="marca"><div class="marca-icone"><i class="fa-solid fa-compass"></i></div>'
            '<div><div class="marca-nome">Turismo inteligente</div>'
            '<div class="marca-sub">Descobre Portugal</div></div></div>')


def iniciais(nome: str) -> str:
    """'Utilizador 1' -> 'U1'."""
    partes = nome.split()
    return "".join(p[0] for p in partes[:2]).upper() or "?"


def avatar(nome: str, tamanho: int) -> str:
    return (f'<div class="avatar" style="width:{tamanho}px;height:{tamanho}px;'
            f'font-size:{tamanho // 2.6:.0f}px">{escape(iniciais(nome))}</div>')


def cartao_conta(utilizador: dict) -> str:
    """Quem tem a sessão aberta (barra lateral, HTML)."""
    return (f'<div class="conta">{avatar(utilizador["nome"], 38)}<div style="min-width:0">'
            f'<div style="font-weight:600">{escape(utilizador["nome"])}</div>'
            f'<div class="conta-email">{escape(utilizador["email"])}</div></div></div>')


# ---------- capa e cabeçalhos ----------

def capa(titulo: str, subtitulo: str, poi_capa: dict | None, altura: int = 360,
         com_pesquisa: bool = False) -> None:
    """Foto grande com o título por cima (como a página inicial de um site de turismo).
    com_pesquisa=True deixa espaço em baixo para a caixa de pesquisa."""
    foto = foto_principal(poi_capa) if poi_capa else None
    escurecer = "linear-gradient(to top, rgba(8,30,38,.85), rgba(8,30,38,.15) 65%)"
    if foto:
        fundo = f"background-image:{escurecer},url('{escape(foto['url'])}')"
        credito_html = (f'<div class="capa-credito">{escape(poi_capa["nome"])} · '
                        f'Foto: {escape(foto["autor"])}</div>')
    else:
        fundo = f"background:linear-gradient(120deg,{COR_ESCURA},{COR_PRINCIPAL})"
        credito_html = ""
    classe = "capa capa-pesquisa" if com_pesquisa else "capa"
    html(f'<div class="{classe}" style="height:{altura}px;{fundo}">'
         f'<div class="capa-texto"><h1>{escape(titulo)}</h1><p>{escape(subtitulo)}</p></div>'
         f'{credito_html}</div>')


def cabecalho(titulo: str, subtitulo: str, icone_fa: str) -> None:
    """Faixa azul-petróleo no topo das páginas Mapa, Para ti e Perfil."""
    html(f'<div class="cabecalho"><div class="cabecalho-icone">'
         f'<i class="fa-solid {icone_fa}"></i></div>'
         f'<div><h1>{escape(titulo)}</h1><p>{escape(subtitulo)}</p></div></div>')


def titulo_seccao(titulo: str, nota: str = "") -> None:
    """Título de uma secção, com uma nota à direita."""
    html(f'<div class="seccao"><div class="seccao-titulo">{escape(titulo)}</div>'
         f'<span>{escape(nota)}</span></div>')


# ---------- peças das páginas ----------

def mosaico_categoria(categoria: str) -> str:
    """Quadrado de uma categoria (página Explorar, HTML)."""
    return (f'<div class="mosaico"><div class="mosaico-icone" style="background:'
            f'{cor_css(categoria, .14)}">{icone(categoria, 20, cor_css(categoria))}</div>'
            f'<div class="mosaico-nome">{escape(categoria.capitalize())}</div></div>')


def destaque_poi(poi: dict) -> str:
    """Foto do local com o nome por cima (secção 'Imperdíveis', HTML)."""
    foto = foto_principal(poi)
    if foto:
        fundo = f"background-image:url('{escape(foto['url'])}')"
    else:
        fundo = (f"background:linear-gradient(135deg,{cor_css(poi['categoria'])},"
                 f"{cor_css(poi['categoria'], .55)})")
    media = ""
    if poi.get("media") is not None:   # média das avaliações (Imperdíveis vindos do MongoDB)
        media = (f' · <i class="fa-solid fa-star" style="color:#F5B301"></i> '
                 f'{poi["media"]:.1f}'.replace(".", ","))
    return (f'<div class="destaque" style="{fundo}"><div class="destaque-texto">'
            f'<div class="destaque-nome">{escape(poi["nome"])}</div>'
            f'<div class="destaque-meta">{escape(poi["categoria"].capitalize())} · '
            f'{escape(poi["cidade"])}{media}</div></div></div>')


def texto_poi(poi: dict, info: str, extra: str = "") -> str:
    """Chip da categoria, nome, informação e morada de um POI (HTML).
    extra: HTML que fica ao lado do chip (ex.: a distância)."""
    morada = (f'<div class="poi-morada"><i class="fa-solid fa-location-dot" '
              f'style="color:{COR_PRINCIPAL};margin-right:6px"></i>{escape(poi["morada"])}</div>'
              if poi.get("morada") else "")
    return (f'<div style="margin-top:8px">{chip_categoria(poi["categoria"])}{extra}'
            f'<div class="poi-nome">{escape(poi["nome"])}</div>'
            f'<div class="poi-meta">{escape(info)}</div>{morada}</div>')


def numeros(lista: list[tuple[str, str, str]]) -> str:
    """Quadrados com números: [(ícone, valor, rótulo), ...] (HTML)."""
    quadrados = "".join(
        f'<div class="numero"><i class="fa-solid {i} numero-icone"></i>'
        f'<div class="numero-valor">{escape(str(v))}</div>'
        f'<div class="numero-rotulo">{escape(r)}</div></div>'
        for i, v, r in lista
    )
    return f'<div class="numeros">{quadrados}</div>'


def cabecalho_perfil(utilizador: dict) -> str:
    """Avatar, nome e dados da conta (HTML)."""
    dados = [escape(utilizador["email"])]
    if utilizador.get("pais_origem"):
        dados.append(f'<i class="fa-solid fa-earth-europe"></i> '
                     f'{escape(utilizador["pais_origem"])}')
    if utilizador.get("data_registo"):
        dados.append(f"Membro desde {utilizador['data_registo']:%d/%m/%Y}")
    return (f'<div class="perfil">{avatar(utilizador["nome"], 72)}<div>'
            f'<div class="perfil-nome">{escape(utilizador["nome"])}</div>'
            f'<div class="perfil-dados">{" · ".join(dados)}</div></div></div>')


# ---------- fotografias ----------

def cartao_categoria(categoria: str, altura: int, texto: bool = True) -> str:
    """Retângulo com a cor e o ícone da categoria (HTML)."""
    legenda_html = (f'<span style="font-size:13px;opacity:.9;margin-top:8px">'
                    f'{escape(categoria)}</span>' if texto else "")
    return (
        f'<div style="width:100%;height:{altura}px;border-radius:12px;display:flex;'
        f'flex-direction:column;align-items:center;justify-content:center;color:white;'
        f'background:linear-gradient(135deg,{cor_css(categoria)},{cor_css(categoria, .55)})">'
        f'{icone(categoria, max(altura // 4, 20))}{legenda_html}</div>'
    )


def imagem(url: str, altura: int) -> str:
    """Foto recortada para caber num retângulo de altura fixa (HTML)."""
    return (f'<{IMG} {SRC}="{escape(url)}" loading="lazy" style="width:100%;height:{altura}px;'
            f'object-fit:cover;border-radius:12px;display:block">')


def imagem_poi(poi: dict, altura: int = 120) -> str:
    """A foto do sítio, ou o cartão da categoria se não houver (HTML)."""
    foto = foto_principal(poi)
    return imagem(foto["url"], altura) if foto else cartao_categoria(poi["categoria"], altura)


def credito(foto: dict) -> str:
    """'Foto: autor · licença · Wikimedia Commons' (texto para st.caption)."""
    partes = [f"Foto: {foto['autor']}"]
    if foto.get("licenca"):
        partes.append(foto["licenca"])
    if foto.get("pagina"):
        partes.append(f"[Wikimedia Commons]({foto['pagina']})")
    return " · ".join(partes)


def outras_fotos_poi(poi: dict) -> None:
    """Página do POI: créditos da foto da capa e as outras fotos do sítio."""
    fotos = fotos_do_sitio(poi)
    if not fotos:
        foto = foto_principal(poi)    # foto ilustrativa (tema ou categoria)
        if foto:
            st.caption("Imagem ilustrativa (não é do próprio local) · " + credito(foto))
        else:
            st.caption("Ainda não temos fotografias deste local.")
        return
    st.caption(credito(fotos[0]))      # créditos da foto que está na capa
    if len(fotos) > 1:
        colunas = st.columns(3)
        for coluna, foto in zip(colunas, fotos[1:4]):
            with coluna:
                html(imagem(foto["url"], 110))
                st.caption(credito(foto))


def arredores_poi(poi: dict) -> None:
    """Fotos tiradas ao lado do sítio, numa secção à parte."""
    fotos = fotos_arredores(poi)
    if not fotos:
        return
    with st.expander(f"Nos arredores ({len(fotos)} fotografias)", icon=":material/photo_library:"):
        st.caption("Fotografias tiradas perto deste local. Podem não mostrar o próprio local.")
        colunas = st.columns(4)
        for coluna, foto in zip(colunas, fotos[:4]):
            with coluna:
                html(imagem(foto["url"], 110))
                st.caption(credito(foto))



# ---------- avaliações (MongoDB) ----------

def estrelas(valor: float | None, tamanho: int = 14) -> str:
    """Cinco estrelas: cheias, meia ou vazias, conforme o valor (0 a 5) (HTML)."""
    valor = valor or 0
    partes = []
    for i in range(1, 6):
        if valor >= i:
            classe = "fa-solid fa-star"
        elif valor >= i - 0.5:
            classe = "fa-solid fa-star-half-stroke"
        else:
            classe = "fa-regular fa-star"
        partes.append(f'<i class="{classe}"></i>')
    return f'<span class="estrelas" style="font-size:{tamanho}px">{"".join(partes)}</span>'


def media_avaliacoes(media: float | None, contagem: int) -> str:
    """Média grande, estrelas e número de avaliações (HTML)."""
    if not contagem:
        return ('<div class="media"><div class="media-texto">Ainda ninguém avaliou este local. '
                'Sê o primeiro!</div></div>')
    texto = "1 avaliação" if contagem == 1 else f"{contagem} avaliações"
    return (f'<div class="media"><div class="media-valor">{media:.1f}</div>'
            f'<div>{estrelas(media, 20)}<div class="media-texto">{texto}</div></div></div>')


def comentario(review: dict, autor: str, titulo: str | None = None) -> str:
    """Cartão de um comentário: avatar, nome, estrelas, data e texto (HTML).
    titulo: no Perfil mostra o nome do local em vez do nome do autor."""
    nome = titulo or autor
    return (f'<div class="comentario"><div class="comentario-topo">{avatar(autor, 34)}<div>'
            f'<div class="comentario-nome">{escape(nome)}</div>'
            f'<div>{estrelas(review.get("rating"), 12)} '
            f'<span class="comentario-data">· {review["created_at"]:%d/%m/%Y}</span></div>'
            f'</div></div><div class="comentario-texto">{escape(review["text"])}</div></div>')


def distancia(metros: float) -> str:
    """'350 m' ou '1,2 km', num chip (HTML)."""
    texto = f"{metros:.0f} m" if metros < 1000 else f"{metros / 1000:.1f} km".replace(".", ",")
    return (f'<span class="distancia"><i class="fa-solid fa-person-walking"></i>'
            f'{texto}</span>')