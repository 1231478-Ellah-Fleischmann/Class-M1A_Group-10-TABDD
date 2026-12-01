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
from app.services.localizacao_service import com_coordenadas  # noqa: E402
from app.services.perfil_service import (  # noqa: E402
    alternar_favorito,
    criar_conta,
    entrar,
    obter_favoritos,
    pois_favoritos,
    recomendacoes_para,
    resumo_favoritos,
)
from app.services.historico_service import historico, registar_visita  # noqa: E402
from app.services.reviews_service import (  # noqa: E402
    avaliacoes_do_utilizador,
    guardar_interesses,
    guardar_review,
    preferencia_interesses,
    resumo_avaliacoes_poi,
    review_do_utilizador,
    reviews_do_poi,
)
from app.services.pois_service import (  # noqa: E402
    get_mysql,
    interpretar_pesquisa,
    listar_filtros,
    obter_poi,
    pesquisar_pois,
    semelhantes,
    todos_os_pois,
)
from app.ui.mapa import legenda, mapa_pois  # noqa: E402
from app.ui.mapa_agrupado import mapa_agrupado  # noqa: E402
from app.ui.visual import arredores_poi, carregar_estilos, galeria_poi, imagem_poi  # noqa: E402

st.set_page_config(page_title="Turismo inteligente", page_icon="🧭", layout="wide")
carregar_estilos()  # classe dos ícones das categorias

PAGINA_EXPLORAR = "🔎 Explorar"
PAGINA_PARA_TI = "✨ Para ti"
PAGINA_MAPA = "🗺️ Mapa"
PAGINA_PERFIL = "👤 Perfil"

# Memória entre cliques
st.session_state.setdefault("utilizador", None)  # dicionário do utilizador com sessão
st.session_state.setdefault("poi_id", None)      # POI aberto (None = nenhum)
st.session_state.setdefault("resultados", [])    # últimos resultados da pesquisa
st.session_state.setdefault("detetados", "")     # filtros detetados no texto
st.session_state.setdefault("limite", 5)
st.session_state.setdefault("versao_mapa", 0)    # muda a cada clique no mapa (ver mapa_clicavel)
st.session_state.setdefault("selecionado", None)  # POI clicado na página Mapa
st.session_state.setdefault("ultima_visita", None)  # para registar cada visita uma só vez

# Manter os valores dos campos quando não estão desenhados (ex.: ao abrir um POI)
for chave in ("texto", "cidade", "categoria", "limite", "cidade_para_ti",
              "mapa_cidade", "mapa_categorias", "mapa_nome", "perfil_cidade"):
    if chave in st.session_state:
        st.session_state[chave] = st.session_state[chave]


@st.cache_resource(show_spinner="A preparar a aplicação (modelo e ligações)...")
def preparar_app() -> bool:
    """Corre uma vez quando o Streamlit arranca: carrega o modelo e faz uma pesquisa
    de aquecimento, para abrir as ligações ao Qdrant e ao MySQL."""
    get_model()
    pesquisar_pois("aquecimento", limit=1)
    return True


@st.cache_data(ttl=600)
def opcoes_filtros() -> tuple[list[str], list[str]]:
    """Cidades e categorias (vêm do serviço; guardadas 10 minutos)."""
    return listar_filtros()


@st.cache_data(ttl=600, show_spinner="A carregar os locais...")
def locais_do_mapa() -> list[dict]:
    """Todos os POIs com coordenadas (guardados 10 minutos)."""
    return com_coordenadas(todos_os_pois())


# ---------- ações dos botões ----------

def abrir_poi(poi_id: int) -> None:
    st.session_state.poi_id = poi_id


def voltar() -> None:
    st.session_state.poi_id = None
    st.session_state.ultima_visita = None


def sair() -> None:
    st.session_state.utilizador = None
    st.session_state.poi_id = None


# ---------- pequenas peças reutilizadas ----------

def subir_ao_topo(chave: int) -> None:
    """O Streamlit mantém a posição do scroll; isto sobe a página ao topo."""
    ETIQUETA = "scr" + "ipt"
    codigo = f"""
        // poi {chave}
        const doc = window.parent.document;
        ['[data-testid="stMain"]', '[data-testid="stAppViewContainer"]', 'section.main']
            .forEach(s => {{ const e = doc.querySelector(s); if (e) e.scrollTo(0, 0); }});
        window.parent.scrollTo(0, 0);
    """
    components.html(f"<{ETIQUETA}>{codigo}</{ETIQUETA}>", height=0)


def mapa_clicavel(pois: list[dict], nome: str, destaque_id: int | None = None,
                  altura: int = 450) -> None:
    """Mapa em que clicar num ponto abre a página desse POI.
    A chave do mapa muda depois de cada clique, para o clique antigo não ficar
    'preso' e voltar a abrir o mesmo POI quando se regressa à página."""
    pontos = com_coordenadas(pois)
    legenda([p["categoria"] for p in pontos])
    clicado = mapa_pois(pontos, chave=f"{nome}-{st.session_state.versao_mapa}",
                        destaque_id=destaque_id, altura=altura)
    st.caption("Passa o rato pelos pontos; clica para abrir o local.")
    if clicado is not None and clicado != st.session_state.poi_id:
        st.session_state.versao_mapa += 1
        st.session_state.poi_id = clicado
        st.rerun()


def linha_info(p: dict) -> str:
    """Categoria · cidade · preço."""
    partes = [p["categoria"], p["cidade"]]
    if p.get("preco_medio") is not None:
        preco = float(p["preco_medio"])
        partes.append("Gratuito" if preco == 0 else f"~{preco:.0f} €")
    return " · ".join(partes)


def mostrar_poi(p: dict, chave: str) -> None:
    """Cartão de um POI: foto (ou cartão da categoria) à esquerda, dados à direita."""
    with st.container(border=True):
        col_foto, col_texto = st.columns([1, 2])
        with col_foto:
            st.markdown(imagem_poi(p, altura=120), unsafe_allow_html=True)
        with col_texto:
            st.markdown(f"**{p['nome']}**")
            info = linha_info(p)
            if "score" in p:
                info += f" · semelhança {p['score']:.3f}"
            st.caption(info)
            if p.get("morada"):
                st.write(f"📍 {p['morada']}")
            if p["origem"] == "qdrant":
                st.caption("⚠️ Detalhes indisponíveis (POI não encontrado no MySQL).")
            st.button("Ver detalhes", key=f"{chave}-{p['id']}", on_click=abrir_poi,
                      args=(p["id"],))


def botao_favorito(utilizador: dict | None, poi_id: int) -> None:
    """❤️ guardar / 💔 remover dos favoritos (MySQL)."""
    if not utilizador:
        st.caption("Entra na tua conta para guardar este local nos favoritos.")
        return
    e_favorito = poi_id in obter_favoritos(utilizador["id"])
    rotulo = "💔 Remover dos favoritos" if e_favorito else "❤️ Guardar nos favoritos"
    if st.button(rotulo, key=f"fav-{poi_id}"):
        erro = alternar_favorito(utilizador["id"], poi_id, guardar=not e_favorito)
        if erro:
            st.warning(erro)
        else:
            st.rerun()


# ---------- barra lateral: menu e conta ----------

def barra_lateral() -> dict | None:
    with st.sidebar:
        st.header("🧭 Turismo inteligente")
        st.radio("Página", [PAGINA_EXPLORAR, PAGINA_MAPA, PAGINA_PARA_TI, PAGINA_PERFIL],
                 key="pagina", on_change=voltar)
        st.divider()

        utilizador = st.session_state.utilizador
        if utilizador:
            st.success(f"Olá, **{utilizador['nome']}**!")
            st.caption(utilizador["email"])
            st.button("Sair", on_click=sair)
            return utilizador

        st.subheader("👤 Conta")
        tab_entrar, tab_criar = st.tabs(["Entrar", "Criar conta"])
        with tab_entrar:
            with st.form("login"):
                email = st.text_input("Email", placeholder="utilizador1@exemplo.pt")
                if st.form_submit_button("Entrar"):
                    u = entrar(email)
                    if u:
                        st.session_state.utilizador = u
                        st.rerun()
                    st.error("Conta não encontrada. Cria uma no separador ao lado.")
        with tab_criar:
            with st.form("registo"):
                nome = st.text_input("Nome")
                email_novo = st.text_input("Email")
                pais = st.text_input("País (opcional)")
                if st.form_submit_button("Criar conta"):
                    u, erro = criar_conta(nome, email_novo, pais)
                    if erro:
                        st.error(erro)
                    else:
                        st.session_state.utilizador = u
                        st.rerun()
        st.caption("Sem conta, podes pesquisar como visitante.")
    return None


# ---------- páginas ----------

def pagina_pesquisa() -> None:
    cidades, categorias = opcoes_filtros()

    st.title("🔎 Explorar")
    st.caption("Descreve o que procuras por palavras tuas")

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

    resultados = st.session_state.resultados
    if not resultados:
        return
    if st.session_state.detetados:
        st.caption(f"🔎 Filtros detetados no texto: {st.session_state.detetados}")

    col_lista, col_mapa = st.columns([3, 2])
    with col_lista:
        for p in resultados:
            mostrar_poi(p, "pesquisa")
    with col_mapa:
        mapa_clicavel(resultados, "mapa-pesquisa")


def na_cidade(cidade: str) -> str:
    """'no Porto', mas 'em Lisboa', 'em Braga'..."""
    return "no Porto" if cidade == "Porto" else f"em {cidade}"


def pagina_poi(poi_id: int, utilizador: dict | None) -> None:
    subir_ao_topo(poi_id)
    st.button("← Voltar", on_click=voltar)

    poi = obter_poi(poi_id)
    if poi is None:
        st.error("POI não encontrado.")
        return
        # Histórico (MongoDB): registar a visita uma vez por abertura, não a cada clique
    if utilizador and st.session_state.ultima_visita != poi_id:
        st.session_state.ultima_visita = poi_id
        registar_visita(utilizador["id"], poi_id)

    inicio = time.perf_counter()
    with st.spinner("A procurar locais semelhantes..."):
        nesta_cidade, outros_destinos = semelhantes(poi["id"], poi["cidade"])
    tempo = (time.perf_counter() - inicio) * 1000

    # Fotos e dados do POI
    st.title(poi["nome"])
    st.caption(linha_info(poi))
    col_fotos, col_info = st.columns([3, 2])
    with col_fotos:
        galeria_poi(poi)      # foto grande + outras fotos do sítio + créditos
    with col_info:
        if poi.get("morada"):
            st.write(f"📍 {poi['morada']}")
        if poi.get("descricao"):
            st.write(poi["descricao"])
        if poi["origem"] == "qdrant":
            st.caption("⚠️ Detalhes indisponíveis (POI não encontrado no MySQL).")
        botao_favorito(utilizador, poi_id)

    st.divider()
    st.subheader("⭐ Avaliações")
    resumo, mongo_disponivel = resumo_avaliacoes_poi(poi_id)
    if mongo_disponivel and resumo:
        rating_summary = resumo.get("rating_summary", {})
        if rating_summary.get("count", 0):
            st.caption(
                f"Média: {rating_summary['average']:.2f}/5 "
                f"({rating_summary['count']} avaliações)"
            )
    if utilizador:
        minha_review, review_disponivel = review_do_utilizador(utilizador["id"], poi_id)
        if review_disponivel:
            with st.form(f"avaliacao-poi-{poi_id}"):
                rating = st.select_slider(
                    "A tua classificação",
                    options=[1, 2, 3, 4, 5],
                    value=min(max(minha_review.get("rating", 5), 1), 5)
                    if minha_review else 5,
                    format_func=lambda value: f"{value} estrela" if value == 1
                    else f"{value} estrelas",
                )
                text = st.text_area(
                    "Comentário",
                    value=minha_review.get("text", "") if minha_review else "",
                    max_chars=5000,
                )
                if st.form_submit_button("Guardar avaliação"):
                    if not text.strip():
                        st.error("Escreve um comentário antes de guardar.")
                    else:
                        erro = guardar_review(utilizador["id"], poi_id, rating, text.strip())
                        if erro:
                            st.error(erro)
                        else:
                            st.success("Avaliação guardada.")
                            st.rerun()
        else:
            st.info("As avaliações ficam disponíveis quando o MongoDB estiver ligado.")
    else:
        st.info("Entra na tua conta para avaliar este local.")

    reviews, reviews_disponiveis = reviews_do_poi(poi_id)
    if reviews_disponiveis:
        if not reviews:
            st.caption("Ainda não há comentários para este local.")
        for review in reviews:
            estrelas = review.get("rating")
            classificacao = f"{estrelas}/5 ⭐" if estrelas else "Sem classificação"
            st.markdown(f"**{classificacao}** · {review['created_at']:%d/%m/%Y}")
            st.write(review["text"])
    elif mongo_disponivel:
        st.caption("Não foi possível carregar os comentários neste momento.")

    arredores_poi(poi)        # fotos tiradas ao lado (secção à parte)

    # Semelhantes na mesma cidade: lista e mapa lado a lado
    st.divider()
    st.subheader(f"Também {na_cidade(poi['cidade'])}")
    st.caption(f"⏱️ Semelhantes: {tempo:.0f} ms")
    col_lista, col_mapa = st.columns([3, 2])
    with col_lista:
        for p in nesta_cidade:
            mostrar_poi(p, "cidade")
    with col_mapa:
        # O POI (maior) e os semelhantes da mesma cidade
        mapa_clicavel([poi] + nesta_cidade, "mapa-poi", destaque_id=poi["id"], altura=420)

    # Semelhantes noutras cidades, em 2 colunas
    st.subheader("Noutros destinos")
    colunas = st.columns(2)
    for i, p in enumerate(outros_destinos):
        with colunas[i % 2]:
            mostrar_poi(p, "outros")


def pagina_mapa() -> None:
    st.title("🗺️ Mapa")
    st.caption("Todos os locais. Os pontos próximos juntam-se num círculo com o número "
               "de locais; aproxima o mapa ou clica no círculo para os separar.")

    todos = locais_do_mapa()
    cidades = sorted({p["cidade"] for p in todos})
    categorias = sorted({p["categoria"] for p in todos})

    col_cidade, col_nome = st.columns([1, 2])
    cidade = col_cidade.selectbox("Cidade", ["Todas"] + cidades, key="mapa_cidade")
    nome = col_nome.text_input("Procurar pelo nome", placeholder="ex.: Sé", key="mapa_nome")
    escolhidas = st.pills("Categorias", categorias, selection_mode="multi",
                          key="mapa_categorias")

    pois = [
        p for p in todos
        if (cidade == "Todas" or p["cidade"] == cidade)
        and (not escolhidas or p["categoria"] in escolhidas)
        and nome.strip().lower() in p["nome"].lower()
    ]
    st.caption(f"{len(pois)} de {len(todos)} locais")
    if not pois:
        st.info("Nenhum local com estes filtros.")
        return

    col_mapa, col_info = st.columns([3, 1])
    with col_mapa:
        legenda([p["categoria"] for p in pois])
        # A chave muda com os filtros, para o mapa voltar a enquadrar os pontos
        chave = f"mapa-geral-{cidade}-{'-'.join(sorted(escolhidas))}-{nome.strip().lower()}"
        clicado = mapa_agrupado(pois, chave=chave)
    if clicado is not None:
        st.session_state.selecionado = clicado

    with col_info:
        selecionado = next((p for p in pois if p["id"] == st.session_state.selecionado), None)
        if selecionado:
            with st.container(border=True):
                st.markdown(imagem_poi(selecionado, altura=160), unsafe_allow_html=True)
                st.markdown(f"**{selecionado['nome']}**")
                st.caption(linha_info(selecionado))
                if selecionado.get("morada"):
                    st.write(f"📍 {selecionado['morada']}")
                st.button("Ver detalhes", key=f"mapa-geral-{selecionado['id']}",
                          on_click=abrir_poi, args=(selecionado["id"],),
                          use_container_width=True)
        else:
            st.info("Clica num ponto do mapa para veres o local aqui.")


def pagina_para_ti(utilizador: dict | None) -> None:
    st.title("✨ Para ti")
    if not utilizador:
        st.info("Entra na tua conta (na barra lateral) para veres recomendações personalizadas.")
        return

    favoritos = pois_favoritos(utilizador["id"])
    with st.expander(f"❤️ Os teus favoritos ({len(favoritos)})"):
        if not favoritos:
            st.write("Ainda não tens favoritos.")
        for p in favoritos:
            st.button(f"{p['nome']} · {p['categoria']} · {p['cidade']}",
                      key=f"lista-fav-{p['id']}", on_click=abrir_poi, args=(p["id"],))

    cidades, _ = opcoes_filtros()
    cidade = st.selectbox("Para onde vais a seguir?", ["Qualquer cidade"] + cidades,
                          key="cidade_para_ti")
    with st.spinner("A preparar as tuas recomendações..."):
        recomendacoes = recomendacoes_para(
            utilizador["id"], cidade=None if cidade == "Qualquer cidade" else cidade
        )

    st.subheader("Recomendações personalizadas")
    if not recomendacoes:
        st.info("Não encontrámos recomendações para esta cidade.")
        return
    col_lista, col_mapa = st.columns([3, 2])
    with col_lista:
        for p in recomendacoes:
            mostrar_poi(p, "para-ti")
    with col_mapa:
        mapa_clicavel(recomendacoes, "mapa-para-ti")

TIPOS_EVENTO = {
    "favorito": "❤️ Guardaste nos favoritos",
    "view": "👀 Visitaste",
    "review": "⭐ Avaliaste",
    "rating": "⭐ Avaliaste",
}


def cartao_favorito(p: dict, utilizador: dict) -> None:
    """Cartão de um favorito: foto em cima, dados e botões em baixo."""
    with st.container(border=True):
        st.markdown(imagem_poi(p, altura=150), unsafe_allow_html=True)
        st.markdown(f"**{p['nome']}**")
        st.caption(linha_info(p))
        if p.get("data_adicionado"):
            st.caption(f"Guardado a {p['data_adicionado']:%d/%m/%Y}")
        col_ver, col_remover = st.columns(2)
        col_ver.button("Ver detalhes", key=f"perfil-ver-{p['id']}", on_click=abrir_poi,
                       args=(p["id"],), use_container_width=True)
        if col_remover.button("💔 Remover", key=f"perfil-rem-{p['id']}",
                              use_container_width=True):
            erro = alternar_favorito(utilizador["id"], p["id"], guardar=False)
            if erro:
                st.warning(erro)
            else:
                st.rerun()


def pagina_perfil(utilizador: dict | None) -> None:
    st.title("👤 Perfil")
    if not utilizador:
        st.info("Entra na tua conta (na barra lateral) para veres o teu perfil.")
        return

    favoritos = pois_favoritos(utilizador["id"])
    resumo = resumo_favoritos(favoritos)
    perfil_mongo, perfil_disponivel = preferencia_interesses(utilizador["id"])

    # Cabeçalho: dados da conta (MySQL) e números
    col_conta, col_numeros = st.columns([2, 3])
    with col_conta:
        st.subheader(utilizador["nome"])
        st.caption(utilizador["email"])
        if utilizador.get("pais_origem"):
            st.write(f"🌍 {utilizador['pais_origem']}")
        if utilizador.get("data_registo"):
            st.caption(f"Membro desde {utilizador['data_registo']:%d/%m/%Y}")
    with col_numeros:
        m1, m2, m3 = st.columns(3)
        m1.metric("Favoritos", resumo["total"])
        m2.metric("Cidades", resumo["cidades"])
        m3.metric("Categoria preferida", resumo["categoria_top"] or "—")

    with st.expander("⚙️ Preferências para recomendações"):
        if not perfil_disponivel:
            st.caption("Liga o MongoDB para guardar as tuas categorias de interesse.")
        else:
            _, categorias = listar_filtros()
            with st.form("preferencias-perfil"):
                interesses = st.multiselect(
                    "Categorias de interesse",
                    options=categorias,
                    default=(perfil_mongo or {}).get("interests", []),
                )
                if st.form_submit_button("Guardar preferências"):
                    erro = guardar_interesses(utilizador["id"], interesses)
                    if erro:
                        st.error(erro)
                    else:
                        st.success("Preferências guardadas.")
                        st.rerun()

    tab_fav, tab_hist, tab_aval = st.tabs(
        [f"❤️ Favoritos ({resumo['total']})", "🕘 Histórico", "⭐ Avaliações"]
    )

    with tab_fav:
        if not favoritos:
            st.info("Ainda não tens favoritos. Guarda locais com ❤️ na página de cada local.")
        else:
            cidades = sorted({p["cidade"] for p in favoritos})
            cidade = st.selectbox("Cidade", ["Todas"] + cidades, key="perfil_cidade")
            lista = [p for p in favoritos if cidade == "Todas" or p["cidade"] == cidade]
            colunas = st.columns(3)
            for i, p in enumerate(lista):
                with colunas[i % 3]:
                    cartao_favorito(p, utilizador)
            with st.expander("🗺️ Ver favoritos no mapa"):
                mapa_clicavel(lista, "mapa-perfil", altura=400)

    with tab_hist:
        eventos, com_mongo = historico(utilizador["id"])
        if not com_mongo:
            st.caption("ℹ️ Por agora o histórico mostra os favoritos guardados (MySQL). "
                       "As visitas aos locais aparecem quando o MongoDB estiver ligado.")
        if not eventos:
            st.write("Ainda não há atividade.")
        for i, e in enumerate(eventos):
            p = e["poi"]
            with st.container(border=True):
                col_foto, col_texto, col_botao = st.columns([1, 5, 2])
                with col_foto:
                    st.markdown(imagem_poi(p, altura=60), unsafe_allow_html=True)
                with col_texto:
                    st.markdown(f"{TIPOS_EVENTO.get(e['tipo'], e['tipo'])} · **{p['nome']}**")
                    st.caption(f"{e['quando']:%d/%m/%Y %H:%M} · {linha_info(p)}")
                with col_botao:
                    st.button("Abrir", key=f"hist-{i}-{p['id']}", on_click=abrir_poi,
                              args=(p["id"],), use_container_width=True)

    with tab_aval:
        avaliacoes, disponivel = avaliacoes_do_utilizador(utilizador["id"])
        if not disponivel:
            st.info("Liga o MongoDB para veres as tuas avaliações.")
        elif not avaliacoes:
            st.info("Ainda não avaliaste nenhum local.")
        else:
            mysql_repo = get_mysql()
            detalhes = (
                {p["id"]: p for p in mysql_repo.obter_pois_por_ids(
                    list({r["poi_id"] for r in avaliacoes})
                )}
                if mysql_repo else {}
            )
            for avaliacao in avaliacoes:
                poi = detalhes.get(avaliacao["poi_id"])
                nome = poi["nome"] if poi else f"POI {avaliacao['poi_id']}"
                st.markdown(f"**{nome}** · {avaliacao.get('rating', '—')}/5 ⭐")
                st.caption(f"Avaliado a {avaliacao['created_at']:%d/%m/%Y}")
                st.write(avaliacao["text"])
# ---------- arranque ----------

preparar_app()
utilizador = barra_lateral()
if st.session_state.poi_id is not None:
    pagina_poi(st.session_state.poi_id, utilizador)
elif st.session_state.pagina == PAGINA_PARA_TI:
    pagina_para_ti(utilizador)
elif st.session_state.pagina == PAGINA_MAPA:
    pagina_mapa()
elif st.session_state.pagina == PAGINA_PERFIL:
    pagina_perfil(utilizador)
else:
    pagina_pesquisa()