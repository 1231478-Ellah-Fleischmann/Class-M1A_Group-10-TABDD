"""Mapas da app (pydeck, que já vem instalado com o Streamlit)."""

import pandas as pd
import pydeck as pdk
import streamlit as st

# Uma cor (vermelho, verde, azul) por categoria
CORES = {
    "restaurante": (230, 57, 70),
    "café": (150, 90, 50),
    "bar": (142, 68, 173),
    "museu": (41, 128, 185),
    "praia": (241, 196, 15),
    "miradouro": (22, 160, 133),
    "igreja": (127, 140, 141),
    "monumento": (211, 84, 0),
    "parque": (39, 174, 96),
    "mercado": (255, 127, 80),
    "atividade": (232, 67, 147),
}
COR_OUTRA = (100, 100, 100)


def legenda(categorias: list[str]) -> None:
    """Legenda das cores: ● restaurante  ● museu ..."""
    partes = [f'<span style="color:rgb{CORES.get(c, COR_OUTRA)}; font-size:1.2em">●</span> {c}'
              for c in sorted(set(categorias))]
    st.markdown(" &nbsp; ".join(partes), unsafe_allow_html=True)


def _zoom(df: pd.DataFrame) -> int:
    """Zoom conforme a distância entre os pontos (mesma rua -> perto; país -> longe)."""
    extensao = max(df["lat"].max() - df["lat"].min(), df["lon"].max() - df["lon"].min())
    if extensao < 0.05:
        return 13
    if extensao < 0.3:
        return 11
    if extensao < 1.5:
        return 8
    return 6


def mapa_pois(pois: list[dict], chave: str, destaque_id: int | None = None,
              altura: int = 450) -> int | None:
    """Desenha os POIs (que têm 'lat' e 'lon') e devolve o id do POI clicado, ou None."""
    linhas = [
        {
            "id": p["id"],
            "nome": p["nome"],
            "categoria": p["categoria"],
            "cidade": p["cidade"],
            "lat": p["lat"],
            "lon": p["lon"],
            "cor": list(CORES.get(p["categoria"], COR_OUTRA)),
            "raio": 220 if p["id"] == destaque_id else 90,
        }
        for p in pois
    ]
    if not linhas:
        st.caption("Sem localização para mostrar no mapa.")
        return None

    df = pd.DataFrame(linhas)
    camada = pdk.Layer(
        "ScatterplotLayer",
        id="pois",
        data=df,
        get_position="[lon, lat]",
        get_fill_color="cor",
        get_radius="raio",
        radius_min_pixels=6,
        radius_max_pixels=20,
        stroked=True,
        get_line_color=[255, 255, 255],
        line_width_min_pixels=1,
        pickable=True,
    )
    vista = pdk.ViewState(latitude=df["lat"].mean(), longitude=df["lon"].mean(), zoom=_zoom(df))
    deck = pdk.Deck(
        layers=[camada],
        initial_view_state=vista,
        map_provider="carto",
        map_style="light",
        tooltip={"text": "{nome}\n{categoria} · {cidade}"},
    )
    evento = st.pydeck_chart(deck, on_select="rerun", selection_mode="single-object",
                             key=chave, height=altura)
    clicados = evento.selection.get("objects", {}).get("pois", [])
    return int(clicados[0]["id"]) if clicados else None