import sys
from pathlib import Path

import streamlit as st

# O Streamlit corre este ficheiro a partir de app/ui; acrescentamos a raiz do
# repositório ao caminho para os imports "from app...." funcionarem.
RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))

from app.services.embeddings import get_model  # noqa: E402
from app.services.pois_service import listar_filtros, pesquisar_pois  # noqa: E402

st.set_page_config(page_title="Turismo inteligente", page_icon="🧭", layout="wide")


@st.cache_resource(show_spinner="A carregar o modelo de embeddings...")
def carregar_modelo():
    """Carrega o E5 uma única vez (e não a cada clique)."""
    return get_model()


@st.cache_data(ttl=600)
def opcoes_filtros() -> tuple[list[str], list[str]]:
    """Cidades e categorias (vêm do serviço; guardadas 10 minutos)."""
    return listar_filtros()


def mostrar_poi(p: dict) -> None:
    """Desenha o cartão de um POI."""
    with st.container(border=True):
        st.markdown(f"**{p['nome']}**")
        linha = [p["categoria"], p["cidade"]]
        if p.get("preco_medio") is not None:
            preco = float(p["preco_medio"])
            linha.append("Gratuito" if preco == 0 else f"~{preco:.0f} €")
        linha.append(f"semelhança {p['score']:.3f}")
        st.caption(" · ".join(linha))
        if p.get("morada"):
            st.write(f"📍 {p['morada']}")
        if p.get("descricao"):
            st.write(p["descricao"])
        if p["origem"] == "qdrant":
            st.caption("⚠️ Detalhes indisponíveis (POI não encontrado no MySQL).")


carregar_modelo()
cidades, categorias = opcoes_filtros()

st.title("🧭 Turismo inteligente")
st.caption("Pesquisa semântica de pontos de interesse")

with st.form("pesquisa"):
    texto = st.text_input(
        "O que procuras?",
        placeholder="ex.: sítio tranquilo para ver o pôr do sol",
    )
    col1, col2, col3 = st.columns([2, 2, 1])
    cidade = col1.selectbox("Cidade", ["Todas"] + cidades)
    categoria = col2.selectbox("Categoria", ["Todas"] + categorias)
    limite = col3.number_input("Resultados", min_value=1, max_value=20, value=5)
    pesquisar = st.form_submit_button("Pesquisar")

if pesquisar and texto.strip():
    with st.spinner("A pesquisar..."):
        pois = pesquisar_pois(
            texto,
            limit=int(limite),
            cidade=None if cidade == "Todas" else cidade,
            categoria=None if categoria == "Todas" else categoria,
        )
    if not pois:
        st.info("Nenhum POI encontrado com estes filtros.")
    for p in pois:
        mostrar_poi(p)
elif pesquisar:
    st.warning("Escreve o que procuras.")