import json
import sys
from pathlib import Path

import streamlit as st

# O Streamlit corre este ficheiro a partir de app/ui; acrescentamos a raiz do
# repositório ao caminho para os imports "from app...." funcionarem.
RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))

from app.services.embeddings import get_model  # noqa: E402
from app.services.semantic_search import semantic_search  # noqa: E402

st.set_page_config(page_title="Turismo inteligente", page_icon="🧭", layout="wide")


@st.cache_resource(show_spinner="A carregar o modelo de embeddings...")
def carregar_modelo():
    """Carrega o E5 uma única vez (e não a cada clique)."""
    return get_model()


@st.cache_data
def opcoes_filtros() -> tuple[list[str], list[str]]:
    """Cidades e categorias existentes no dataset, para os filtros."""
    with open(RAIZ / "data" / "pois.json", encoding="utf-8") as f:
        pois = json.load(f)
    cidades = sorted({p["cidade"] for p in pois})
    categorias = sorted({p["categoria"] for p in pois})
    return cidades, categorias


carregar_modelo()
cidades, categorias = opcoes_filtros()

st.title("🧭 Turismo inteligente")
st.caption("Pesquisa semântica de pontos de interesse (Qdrant + E5)")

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
    resultados = semantic_search(
        texto,
        limit=int(limite),
        cidade=None if cidade == "Todas" else cidade,
        categoria=None if categoria == "Todas" else categoria,
    )
    if not resultados:
        st.info("Nenhum POI encontrado com estes filtros.")
    for r in resultados:
        with st.container(border=True):
            st.markdown(f"**{r['nome']}**")
            st.caption(f"{r['categoria']} · {r['cidade']} · semelhança {r['score']:.3f}")
elif pesquisar:
    st.warning("Escreve o que procuras.")