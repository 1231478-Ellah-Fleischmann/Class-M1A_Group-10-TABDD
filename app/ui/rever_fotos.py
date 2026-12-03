"""Página à parte para rever as fotografias dos locais e trocar as que não prestam.

Correr a partir da raiz do repositório (com a app principal parada ou noutra porta):
    streamlit run app/ui/rever_fotos.py --server.port 8502

- "Trocar só aqui": esta foto deixa de aparecer SÓ neste local, que recebe outra;
- "Nunca usar": esta foto deixa de aparecer em todos os locais.
O que se escolhe fica em data/fotos_escolhidas.json e data/fotos_excluidas.json,
e a app principal mostra exatamente as mesmas fotos (depois de a reiniciar).
Não precisa de bases de dados: lê só data/pois.json e os ficheiros das fotos.
"""

import sys
from collections import Counter
from pathlib import Path

import streamlit as st

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))

from app.services import fotos_service  # noqa: E402
from app.ui.visual import carregar_estilos, html, imagem  # noqa: E402

st.set_page_config(page_title="Rever fotos", page_icon=":material/photo_library:", layout="wide")
carregar_estilos()

POR_PAGINA = 40
COLUNAS = 4

# Guarda a foto ilustrativa de cada local (assim só muda o local em que se mexe)
fotos_service.recarregar()
fotos_service.guardar_atribuicao()
if "anteriores" not in st.session_state:
    st.session_state.anteriores = []      # cópias para o botão "Desfazer"


def mudar(acao, *argumentos) -> None:
    """Guarda uma cópia (para desfazer), faz a mudança e volta a mostrar a página."""
    st.session_state.anteriores.append(fotos_service.estado())
    acao(*argumentos)
    st.rerun()


pois = fotos_service._pois()
categorias = sorted({p["categoria"] for p in pois})

st.title("Rever fotos")
st.caption("**Trocar só aqui**: o local recebe outra foto e as dos outros locais ficam iguais. "
           "**Nunca usar**: a foto sai de todos os locais.")

col1, col2, col3, col4 = st.columns([2, 3, 1.3, 1.3], vertical_alignment="bottom")
categoria = col1.selectbox("Categoria", categorias)
mostrar = col2.radio("Mostrar", ["Todas", "Só ilustrativas", "Só fotos próprias", "Só repetidas"],
                     horizontal=True)
if col3.button("Desfazer a última", icon=":material/undo:",
               disabled=not st.session_state.anteriores, use_container_width=True):
    fotos_service.repor(st.session_state.anteriores.pop())
    st.rerun()
if col4.button("Repartir de novo", icon=":material/shuffle:", use_container_width=True,
               help="Volta a repartir as fotos ilustrativas desta categoria, para se "
                    "repetirem o menos possível (útil depois de ir buscar mais fotos)."):
    mudar(fotos_service.repartir_de_novo, categoria)

todos = []
for p in pois:
    if p["categoria"] == categoria:
        foto = fotos_service.foto_principal(p)
        todos.append((p, foto, bool(foto and foto.get("ilustrativa"))))

# Quantas vezes cada foto aparece nesta categoria (para ver as repetidas)
usos = Counter(f["url"] for _, f, _ in todos if f)
repetidas = sum(1 for n in usos.values() if n > 1)
st.caption(f"{len(todos)} locais · {len(usos)} fotos diferentes · {repetidas} fotos repetidas")

lista = [(p, f, i) for p, f, i in todos
         if mostrar == "Todas"
         or (mostrar == "Só ilustrativas" and i)
         or (mostrar == "Só fotos próprias" and f and not i)
         or (mostrar == "Só repetidas" and f and usos[f["url"]] > 1)]
if mostrar == "Só repetidas":      # as repetidas lado a lado
    lista.sort(key=lambda t: t[1]["url"])

paginas = max(1, (len(lista) + POR_PAGINA - 1) // POR_PAGINA)
pagina = st.number_input("Página", 1, paginas, 1) if paginas > 1 else 1
inicio = (pagina - 1) * POR_PAGINA

colunas = st.columns(COLUNAS)
for i, (p, foto, ilustrativa) in enumerate(lista[inicio:inicio + POR_PAGINA]):
    with colunas[i % COLUNAS], st.container(border=True):
        if not foto:
            st.warning("Sem foto")
            st.markdown(f"**{p['nome']}** · {p['cidade']}")
            continue
        html(imagem(foto["url"], 170))
        tipo = ("Ilustrativa" if ilustrativa
                else "Wikipédia" if foto.get("tipo") == "wikipedia" else "Foto própria")
        vezes = f" · repetida {usos[foto['url']]}×" if usos[foto["url"]] > 1 else ""
        st.markdown(f"**{p['nome']}**")
        st.caption(f"{p['cidade']} · {tipo}{vezes}")
        if st.button("Trocar só aqui", icon=":material/swap_horiz:", key=f"trocar-{p['id']}",
                     type="primary", use_container_width=True):
            mudar(fotos_service.trocar_so_aqui, p["id"], foto["url"])
        if st.button("Nunca usar", icon=":material/block:", key=f"nunca-{p['id']}",
                     use_container_width=True):
            mudar(fotos_service.nunca_usar, foto["url"])