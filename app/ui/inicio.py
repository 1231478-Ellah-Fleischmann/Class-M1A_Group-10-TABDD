import sys
import time
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

# O Streamlit corre este ficheiro a partir de app/ui; acrescentamos a raiz do
# repositório ao caminho para os imports "from app...." funcionarem.
RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))

from app.services.embeddings import get_model  # noqa: E402
from app.services.pois_service import (  # noqa: E402
    interpretar_pesquisa,
    listar_filtros,
    obter_poi,
    pesquisar_pois,
    semelhantes,
)

st.set_page_config(page_title="Turismo inteligente", page_icon="🧭", layout="wide")

# Memória entre cliques: POI aberto (None = página de pesquisa), últimos resultados
# e filtros que foram detetados no texto
st.session_state.setdefault("poi_id", None)
st.session_state.setdefault("resultados", [])
st.session_state.setdefault("detetados", "")
st.session_state.setdefault("limite", 5)

# Manter o que estava no formulário quando se abre um POI e se volta atrás
# (sem isto, o Streamlit apaga os valores dos campos que não estão desenhados).
for chave in ("texto", "cidade", "categoria", "limite"):
    if chave in st.session_state:
        st.session_state[chave] = st.session_state[chave]


@st.cache_resource(show_spinner="A preparar a aplicação (modelo e ligações)...")
def preparar_app() -> bool:
    """Corre uma vez quando o Streamlit arranca: carrega o modelo e faz uma pesquisa
    de aquecimento, para abrir as ligações ao Qdrant e ao MySQL. Assim, a 1.ª
    pesquisa do utilizador já é rápida."""
    get_model()
    pesquisar_pois("aquecimento", limit=1)
    return True


@st.cache_data(ttl=600)
def opcoes_filtros() -> tuple[list[str], list[str]]:
    """Cidades e categorias (vêm do serviço; guardadas 10 minutos)."""
    return listar_filtros()


def abrir_poi(poi_id: int) -> None:
    st.session_state.poi_id = poi_id


def voltar() -> None:
    st.session_state.poi_id = None


def subir_ao_topo(chave: int) -> None:
    """O Streamlit mantém a posição do scroll; isto sobe a página ao topo.
    A 'chave' muda de POI para POI, para o código correr sempre que se abre um."""
    ETIQUETA = "scr" + "ipt"
    codigo = f"""
        // poi {chave}
        const doc = window.parent.document;
        ['[data-testid="stMain"]', '[data-testid="stAppViewContainer"]', 'section.main']
            .forEach(s => {{ const e = doc.querySelector(s); if (e) e.scrollTo(0, 0); }});
        window.parent.scrollTo(0, 0);
    """
    components.html(f"<{ETIQUETA}>{codigo}</{ETIQUETA}>", height=0)


def linha_info(p: dict) -> str:
    """Categoria · cidade · preço."""
    partes = [p["categoria"], p["cidade"]]
    if p.get("preco_medio") is not None:
        preco = float(p["preco_medio"])
        partes.append("Gratuito" if preco == 0 else f"~{preco:.0f} €")
    return " · ".join(partes)


def mostrar_poi(p: dict, chave: str) -> None:
    """Cartão de um POI, com botão para abrir a página dele."""
    with st.container(border=True):
        st.markdown(f"**{p['nome']}**")
        st.caption(f"{linha_info(p)} · semelhança {p['score']:.3f}")
        if p.get("morada"):
            st.write(f"📍 {p['morada']}")
        if p["origem"] == "qdrant":
            st.caption("⚠️ Detalhes indisponíveis (POI não encontrado no MySQL).")
        st.button("Ver detalhes", key=f"{chave}-{p['id']}", on_click=abrir_poi, args=(p["id"],))


def pagina_pesquisa() -> None:
    cidades, categorias = opcoes_filtros()

    st.title("🧭 Turismo inteligente")
    st.caption("Pesquisa semântica de pontos de interesse")

    with st.form("pesquisa"):
        texto = st.text_input(
            "O que procuras?",
            placeholder="ex.: jantar de peixe em Lisboa",
            key="texto",
        )
        col1, col2, col3 = st.columns([2, 2, 1])
        cidade = col1.selectbox("Cidade", ["Todas"] + cidades, key="cidade")
        categoria = col2.selectbox("Categoria", ["Todas"] + categorias, key="categoria")
        limite = col3.number_input("Resultados", min_value=1, max_value=20, key="limite")
        pesquisar = st.form_submit_button("Pesquisar")

    if pesquisar and not texto.strip():
        st.warning("Escreve o que procuras.")
    elif pesquisar:
        inicio = time.perf_counter()

        # Pesquisa híbrida: cidade/categoria escritas no texto passam a filtros.
        # O que o utilizador escolheu nas listas tem sempre prioridade.
        texto_vetor, cidade_texto, categoria_texto = interpretar_pesquisa(texto, cidades)
        cidade_final = cidade if cidade != "Todas" else cidade_texto
        categoria_final = categoria if categoria != "Todas" else categoria_texto

        detetados = []
        if cidade == "Todas" and cidade_texto:
            detetados.append(f"cidade **{cidade_texto}**")
        if categoria == "Todas" and categoria_texto:
            detetados.append(f"categoria **{categoria_texto}**")
        st.session_state.detetados = ", ".join(detetados)

        with st.spinner("A pesquisar..."):
            st.session_state.resultados = pesquisar_pois(
                texto_vetor,
                limit=int(limite),
                cidade=cidade_final,
                categoria=categoria_final,
            )
        st.caption(f"⏱️ Pesquisa: {(time.perf_counter() - inicio) * 1000:.0f} ms")

        if not st.session_state.resultados:
            st.info("Nenhum POI encontrado com estes filtros.")

    if st.session_state.detetados and st.session_state.resultados:
        st.caption(f"🔎 Filtros detetados no texto: {st.session_state.detetados}")

    for p in st.session_state.resultados:
        mostrar_poi(p, "pesquisa")


def pagina_poi(poi_id: int) -> None:
    subir_ao_topo(poi_id)
    st.button("← Voltar à pesquisa", on_click=voltar)

    poi = obter_poi(poi_id)
    if poi is None:
        st.error("POI não encontrado.")
        return

    st.title(poi["nome"])
    st.caption(linha_info(poi))
    if poi.get("morada"):
        st.write(f"📍 {poi['morada']}")
    if poi.get("descricao"):
        st.write(poi["descricao"])
    if poi["origem"] == "qdrant":
        st.caption("⚠️ Detalhes indisponíveis (POI não encontrado no MySQL).")

    st.divider()
    inicio = time.perf_counter()
    with st.spinner("A procurar locais semelhantes..."):
        nesta_cidade, outros_destinos = semelhantes(poi["id"], poi["cidade"])
    st.caption(f"⏱️ Semelhantes: {(time.perf_counter() - inicio) * 1000:.0f} ms")

    col1, col2 = st.columns(2)
    with col1:
        st.subheader(f"Também em {poi['cidade']}")
        for p in nesta_cidade:
            mostrar_poi(p, "cidade")
    with col2:
        st.subheader("Noutros destinos")
        for p in outros_destinos:
            mostrar_poi(p, "outros")


preparar_app()
if st.session_state.poi_id is None:
    pagina_pesquisa()
else:
    pagina_poi(st.session_state.poi_id)