"""Mapas da app (pydeck, que já vem instalado com o Streamlit)."""

import pandas as pd
import pydeck as pdk
import streamlit as st

from app.services.fotos_service import foto_principal
from app.ui.visual import COR_OUTRA, CORES, ICONE_OUTRO, ICONES


def legenda(categorias: list[str]) -> None:
    """Legenda das categorias: ícone com a cor de cada uma."""
    partes = []
    for c in sorted(set(categorias)):
        r, g, b = CORES.get(c, COR_OUTRA)
        partes.append(
            f'<span style="white-space:nowrap"><span class="icone" style="color:rgb({r},{g},{b});'
            f'font-size:18px;vertical-align:-4px">{ICONES.get(c, ICONE_OUTRO)}</span> {c}</span>'
        )
    st.markdown(" &nbsp; ".join(partes), unsafe_allow_html=True)


def _enquadrar(df: pd.DataFrame) -> pdk.ViewState:
    """Centra o mapa nos pontos e escolhe o zoom conforme a distância entre eles."""
    lat_min, lat_max = df["lat"].min(), df["lat"].max()
    lon_min, lon_max = df["lon"].min(), df["lon"].max()
    extensao = max(lat_max - lat_min, lon_max - lon_min)
    if extensao < 0.01:
        zoom = 15      # praticamente o mesmo sítio
    elif extensao < 0.05:
        zoom = 13      # bairro
    elif extensao < 0.15:
        zoom = 12      # cidade
    elif extensao < 0.4:
        zoom = 10.5    # cidade e arredores
    elif extensao < 1.5:
        zoom = 8.5     # região
    else:
        zoom = 6       # país
    return pdk.ViewState(latitude=(lat_min + lat_max) / 2,
                         longitude=(lon_min + lon_max) / 2, zoom=zoom - 0.5)


def mapa_pois(pois: list[dict], chave: str, destaque_id: int | None = None,
              altura: int = 450) -> int | None:
    """Desenha os POIs (que têm 'lat' e 'lon') e devolve o id do POI clicado, ou None."""
    linhas = []
    for p in pois:
        destaque = p["id"] == destaque_id
        cor = list(CORES.get(p["categoria"], COR_OUTRA))
        foto = foto_principal(p)
        if foto:   # fundo da caixa = foto do sítio, sem ícone
            fundo, icone = f"center/cover no-repeat url({foto['url']})", ""
        else:      # fundo da caixa = cor da categoria, com o ícone
            fundo = "linear-gradient(135deg,rgb({0},{1},{2}),rgba({0},{1},{2},.55))".format(*cor)
            icone = ICONES.get(p["categoria"], ICONE_OUTRO)
        linhas.append({
            "id": p["id"],
            "nome": p["nome"],
            "categoria": p["categoria"],
            "cidade": p["cidade"],
            "lat": p["lat"],
            "lon": p["lon"],
            "fundo": fundo,
            "icone": icone,
            "cor": cor,
            "cor_aureola": cor + [70],             # mesma cor, quase transparente
            "raio": 10 if destaque else 7,
            "raio_aureola": 22 if destaque else 15,
            "contorno": [30, 30, 30] if destaque else [255, 255, 255],
        })
    if not linhas:
        st.caption("Sem localização para mostrar no mapa.")
        return None
    df = pd.DataFrame(linhas)

    # Nota: no pydeck, textos fixos levam aspas lá dentro ("'pixels'");
    # sem elas, o pydeck pensa que é o nome de uma coluna.
    aureola = pdk.Layer(
        "ScatterplotLayer",
        id="aureola",
        data=df,
        get_position="[lon, lat]",
        get_fill_color="cor_aureola",
        get_radius="raio_aureola",
        radius_units="'pixels'",
    )
    pontos = pdk.Layer(
        "ScatterplotLayer",
        id="pois",
        data=df,
        get_position="[lon, lat]",
        get_fill_color="cor",
        get_radius="raio",
        radius_units="'pixels'",       # tamanho fixo no ecrã, seja qual for o zoom
        stroked=True,
        get_line_color="contorno",
        get_line_width=2,
        line_width_units="'pixels'",
        pickable=True,                 # permite passar o rato e clicar
        auto_highlight=True,           # destaca o ponto debaixo do rato
        highlight_color=[255, 255, 255, 110],
    )
    deck = pdk.Deck(
        layers=[aureola, pontos],
        initial_view_state=_enquadrar(df),
        map_provider="carto",
        map_style="road",              # mapa colorido (estradas, parques, água)
        tooltip={
            # O pydeck troca {coluna} pelo valor da coluna (como texto, não como HTML)
            "html": "<div style='height:110px;border-radius:10px;margin-bottom:8px;display:flex;"
                    "align-items:center;justify-content:center;color:white;background:{fundo}'>"
                    "<span class='icone' style='font-size:40px'>{icone}</span></div>"
                    "<b>{nome}</b><br/><span style='opacity:.75'>{categoria} · {cidade}</span>",
            "style": {
                "backgroundColor": "white",
                "color": "#1f2937",
                "fontSize": "13px",
                "padding": "8px",
                "borderRadius": "14px",
                "boxShadow": "0 4px 14px rgba(0,0,0,.18)",
                "width": "200px",
                # à esquerda do ponto, centrada na vertical
                "marginLeft": "-232px",
                "marginTop": "-88px",
            },
        },
    )
    evento = st.pydeck_chart(deck, on_select="rerun", selection_mode="single-object",
                             key=chave, height=altura)
    clicados = evento.selection.get("objects", {}).get("pois", [])
    return int(clicados[0]["id"]) if clicados else None