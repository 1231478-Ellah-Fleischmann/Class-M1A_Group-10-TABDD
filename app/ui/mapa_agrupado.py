"""Página Mapa: todos os POIs num mapa com agrupamento automático (Folium + Leaflet).

Os pontos próximos juntam-se num círculo com o número de locais; ao aproximar
(zoom), o grupo separa-se até se verem os pontos de cada local.
"""

from html import escape

import folium
from folium.plugins import MarkerCluster
from streamlit_folium import st_folium

from app.services.fotos_service import foto_principal
from app.ui.visual import COR_OUTRA, CORES, IMG, SRC

# O mapa é desenhado num quadro à parte, onde a fonte de ícones do Streamlit
# não existe. Usamos a Font Awesome, que o Folium já traz.
# Ícone de cada categoria (parecido com o da legenda)
ICONES_MAPA = {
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
ICONE_MAPA_OUTRO = "fa-location-dot"

# Aspeto dos grupos: círculo escuro com o número de locais, maior quando tem mais
GRUPO_JS = """
function(grupo) {
    var n = grupo.getChildCount();
    var tamanho = n < 10 ? 34 : (n < 50 ? 42 : 52);
    return L.divIcon({
        html: '<div style="width:' + tamanho + 'px;height:' + tamanho + 'px;border-radius:50%;' +
              'background:rgba(31,41,55,.88);color:white;font:600 13px sans-serif;' +
              'display:flex;align-items:center;justify-content:center;' +
              'box-shadow:0 0 0 6px rgba(31,41,55,.22)">' + n + '</div>',
        className: '',
        iconSize: [tamanho, tamanho]
    });
}
"""


def _cor(categoria: str) -> str:
    r, g, b = CORES.get(categoria, COR_OUTRA)
    return f"rgb({r},{g},{b})"


def _icone(categoria: str, tamanho: int) -> str:
    """Ícone da categoria (Font Awesome), em branco."""
    classe = ICONES_MAPA.get(categoria, ICONE_MAPA_OUTRO)
    return f'<i class="fa-solid {classe}" style="font-size:{tamanho}px;color:white"></i>'


def _pino(categoria: str) -> folium.DivIcon:
    """Círculo com a cor e o ícone da categoria."""
    html = (f'<div style="width:28px;height:28px;border-radius:50%;background:{_cor(categoria)};'
            f'border:2px solid white;box-shadow:0 1px 4px rgba(0,0,0,.35);display:flex;'
            f'align-items:center;justify-content:center;color:white">'
            f'{_icone(categoria, 13)}</div>')
    return folium.DivIcon(html=html, icon_size=(28, 28), icon_anchor=(14, 14), class_name="")


def _caixa(p: dict) -> str:
    """Conteúdo da caixa que abre ao clicar num ponto: foto (ou cor da categoria) e nome."""
    foto = foto_principal(p)
    if foto:
        topo = (f'<{IMG} {SRC}="{escape(foto["url"])}" style="width:100%;height:110px;'
                f'object-fit:cover;border-radius:8px;display:block">')
    else:
        topo = (f'<div style="height:110px;border-radius:8px;background:{_cor(p["categoria"])};'
                f'display:flex;align-items:center;justify-content:center;color:white">'
                f'{_icone(p["categoria"], 36)}</div>')
    return (f'<div style="width:200px;font-family:sans-serif">{topo}'
            f'<div style="margin-top:6px;font-weight:600">{escape(p["nome"])}</div>'
            f'<div style="color:#6b7280;font-size:12px">'
            f'{escape(p["categoria"])} · {escape(p["cidade"])}</div></div>')


def chave_coordenadas(lat: float, lon: float) -> tuple[float, float]:
    """Coordenadas arredondadas, para reconhecer o ponto clicado."""
    return round(lat, 5), round(lon, 5)


def mapa_agrupado(pois: list[dict], chave: str, altura: int = 620) -> int | None:
    """Desenha os POIs (com 'lat' e 'lon') agrupados e devolve o id do POI clicado, ou None."""
    # Mapa base do OpenStreetMap (gratuito e sem chave)
    mapa = folium.Map(tiles="OpenStreetMap", control_scale=True)

    grupos = MarkerCluster(
        icon_create_function=GRUPO_JS,
        options={"showCoverageOnHover": False, "maxClusterRadius": 45},
    ).add_to(mapa)

    por_coordenadas = {}
    for p in pois:
        folium.Marker(
            location=[p["lat"], p["lon"]],
            icon=_pino(p["categoria"]),
            tooltip=escape(p["nome"]),
            popup=folium.Popup(_caixa(p), max_width=230),
        ).add_to(grupos)
        por_coordenadas[chave_coordenadas(p["lat"], p["lon"])] = p["id"]

    # Enquadrar todos os pontos
    lats = [p["lat"] for p in pois]
    lons = [p["lon"] for p in pois]
    mapa.fit_bounds([[min(lats), min(lons)], [max(lats), max(lons)]], padding=(20, 20))

    # returned_objects: o Streamlit só volta a correr quando se clica num ponto
    # (e não a cada zoom ou arrasto do mapa, que seria muito lento).
    evento = st_folium(mapa, key=chave, height=altura, use_container_width=True,
                       returned_objects=["last_object_clicked"])
    clicado = (evento or {}).get("last_object_clicked")
    if not clicado:
        return None
    return por_coordenadas.get(chave_coordenadas(clicado["lat"], clicado["lng"]))