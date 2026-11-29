"""Aspeto da app: cor e ícone de cada categoria, fotografias e cartões de categoria
(para os POIs sem foto do sítio)."""

from html import escape

import streamlit as st

from app.services.fotos_service import foto_principal, fotos_arredores, fotos_do_sitio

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

# Ícone de cada categoria (Material Symbols, a fonte de ícones que vem com o Streamlit)
ICONES = {
    "restaurante": "restaurant",
    "café": "local_cafe",
    "bar": "local_bar",
    "museu": "museum",
    "praia": "beach_access",
    "miradouro": "landscape",
    "igreja": "church",
    "monumento": "account_balance",
    "parque": "park",
    "mercado": "storefront",
    "atividade": "kayaking",
}
ICONE_OUTRO = "place"

# Etiquetas HTML escritas em 2 partes
# (o chat onde recebi este código não aceita escrevê-las inteiras)
IMG = "im" + "g"
SRC = "sr" + "c"
ESTILO = "sty" + "le"


def carregar_estilos() -> None:
    """Estilos da app. Chamar uma vez, no início da página."""
    css = (
        # classe 'icone' para mostrar os ícones das categorias
        ".icone{font-family:'Material Symbols Rounded';font-weight:normal;font-style:normal;"
        "line-height:1;letter-spacing:normal;white-space:nowrap;direction:ltr;"
        "font-feature-settings:'liga';font-variation-settings:'FILL' 1;"
        "-webkit-font-smoothing:antialiased;}"
        # deixar a caixa dos pontos sair para fora do mapa, em vez de ficar cortada
        ".stDeckGlJsonChart div{overflow:visible !important;}"
    )
    st.markdown(f"<{ESTILO}>{css}</{ESTILO}>", unsafe_allow_html=True)


def cartao_categoria(categoria: str, altura: int, texto: bool = True) -> str:
    """Retângulo com a cor e o ícone da categoria (HTML)."""
    r, g, b = CORES.get(categoria, COR_OUTRA)
    icone = ICONES.get(categoria, ICONE_OUTRO)
    legenda = (f'<span style="font-size:13px;opacity:.9;margin-top:6px">{escape(categoria)}</span>'
               if texto else "")
    return (
        f'<div style="width:100%;height:{altura}px;border-radius:12px;display:flex;'
        f'flex-direction:column;align-items:center;justify-content:center;color:white;'
        f'background:linear-gradient(135deg,rgba({r},{g},{b},1),rgba({r},{g},{b},.55))">'
        f'<span class="icone" style="font-size:{max(altura // 3, 24)}px">{icone}</span>{legenda}</div>'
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
    with st.expander(f"Nos arredores ({len(fotos)} fotografias)"):
        st.caption("Fotografias tiradas perto deste local. Podem não mostrar o próprio local.")
        colunas = st.columns(4)
        for coluna, foto in zip(colunas, fotos[:4]):
            with coluna:
                st.markdown(imagem(foto["url"], 110), unsafe_allow_html=True)
                st.caption(credito(foto))