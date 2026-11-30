"""Aspeto da app: cores e ícones das categorias, estilos (CSS), fotografias
e cartões de categoria (para os POIs sem foto do sítio)."""

from html import escape

import streamlit as st

from app.services.fotos_service import foto_principal, fotos_arredores, fotos_do_sitio

# Cor principal da app (a mesma do primaryColor em .streamlit/config.toml)
COR_PRINCIPAL = "#0E6E7E"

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

# Etiquetas HTML escritas em 2 partes
# (o chat onde recebi este código não aceita escrevê-las inteiras)
IMG = "im" + "g"
SRC = "sr" + "c"
ESTILO = "sty" + "le"

CSS = """
@import url('FONT_AWESOME');

/* ----- página ----- */
.block-container { padding-top: 2.2rem; max-width: 1320px; }
h1 { font-weight: 700 !important; letter-spacing: -0.02em; }
h2, h3 { font-weight: 650 !important; letter-spacing: -0.01em; }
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
.marca-nome { font-weight: 700; font-size: 1.1rem; line-height: 1.1; }
.marca-sub { font-size: 0.8rem; opacity: .7; }

/* ----- cartões (st.container com key a começar por "cartao") ----- */
[class*="st-key-cartao"] {
    background: white; border: 1px solid #DCE6EA !important; border-radius: 14px !important;
    box-shadow: 0 1px 2px rgba(16,42,52,.04), 0 4px 14px rgba(16,42,52,.05);
    transition: box-shadow .15s ease, transform .15s ease;
}
[class*="st-key-cartao"]:hover {
    box-shadow: 0 2px 4px rgba(16,42,52,.06), 0 10px 24px rgba(16,42,52,.10);
    transform: translateY(-1px);
}

/* ----- legenda das categorias (chips) ----- */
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

/* deixar a caixa dos pontos sair para fora do mapa, em vez de ficar cortada */
.stDeckGlJsonChart div { overflow: visible !important; }
"""


def carregar_estilos() -> None:
    """Estilos da app. Chamar uma vez, no início da página."""
    css = CSS.replace("FONT_AWESOME", FONT_AWESOME).replace("COR_PRINCIPAL", COR_PRINCIPAL)
    st.markdown(f"<{ESTILO}>{css}</{ESTILO}>", unsafe_allow_html=True)


def cor_css(categoria: str, opacidade: float = 1) -> str:
    """Cor da categoria em CSS, ex.: rgba(230,57,70,1)."""
    r, g, b = CORES.get(categoria, COR_OUTRA)
    return f"rgba({r},{g},{b},{opacidade})"


def icone(categoria: str, tamanho: int = 14, cor: str = "white") -> str:
    """Ícone da categoria (HTML)."""
    classe = ICONES.get(categoria, ICONE_OUTRO)
    return f'<i class="fa-solid {classe}" style="font-size:{tamanho}px;color:{cor}"></i>'


def marca() -> str:
    """Logótipo e nome da app, para o topo da barra lateral (HTML)."""
    return ('<div class="marca"><div class="marca-icone"><i class="fa-solid fa-compass"></i></div>'
            '<div><div class="marca-nome">Turismo inteligente</div>'
            '<div class="marca-sub">Descobre Portugal</div></div></div>')


def legenda(categorias: list[str]) -> None:
    """Legenda das categorias: um chip com o ícone e a cor de cada uma."""
    chips = "".join(
        f'<span class="chip"><span class="chip-icone" style="background:{cor_css(c)}">'
        f'{icone(c, 10)}</span>{escape(c)}</span>'
        for c in sorted(set(categorias))
    )
    st.markdown(f'<div class="legenda">{chips}</div>', unsafe_allow_html=True)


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


def galeria_poi(poi: dict) -> None:
    """Página do POI: foto grande, outras fotos do sítio e créditos."""
    fotos = fotos_do_sitio(poi)
    if not fotos:
        st.markdown(cartao_categoria(poi["categoria"], 260), unsafe_allow_html=True)
        st.caption("Ainda não temos fotografias deste local.")
        return
    st.markdown(imagem(fotos[0]["url"], 320), unsafe_allow_html=True)
    st.caption(credito(fotos[0]))
    if len(fotos) > 1:
        colunas = st.columns(3)
        for coluna, foto in zip(colunas, fotos[1:4]):
            with coluna:
                st.markdown(imagem(foto["url"], 110), unsafe_allow_html=True)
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
                st.markdown(imagem(foto["url"], 110), unsafe_allow_html=True)
                st.caption(credito(foto))