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
from app.services.localizacao_service import com_coordenadas, coordenadas  # noqa: E402
from app.services.perfil_service import (  # noqa: E402
    alternar_favorito,
    criar_conta,
    entrar,
    obter_favoritos,
    pois_favoritos,
    recomendacoes_para,
    resumo_favoritos,
)
from app.services.historico_service import (  # noqa: E402
    historico,
    registar_pesquisa,
    registar_visita,
)
from app.services.proximidade_service import pois_perto  # noqa: E402
from app.services.reviews_service import (  # noqa: E402
    avaliacoes_do_utilizador,
    guardar_interesses,
    guardar_review,
    melhores_avaliados,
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
from app.ui.mapa import mapa_pois  # noqa: E402
from app.ui.mapa_agrupado import mapa_agrupado  # noqa: E402
from app.ui.visual import (  # noqa: E402
    ICONE_OUTRO,
    ICONES,
    arredores_poi,
    cabecalho,
    cabecalho_perfil,
    capa,
    carregar_estilos,
    cartao_conta,
    comentario,
    destaque_poi,
    distancia,
    estrelas,
    html,
    imagem_poi,
    legenda,
    marca,
    media_avaliacoes,
    mosaico_categoria,
    numeros,
    outras_fotos_poi,
    texto_poi,
    titulo_seccao,
)

st.set_page_config(page_title="Turismo inteligente", page_icon=":material/explore:", layout="wide")
carregar_estilos()  # tema, cartões, ícones e legenda (app/ui/visual.py)

PAGINA_EXPLORAR = ":material/search: Explorar"
PAGINA_PARA_TI = ":material/auto_awesome: Para ti"
PAGINA_MAPA = ":material/map: Mapa"
PAGINA_PERFIL = ":material/person: Perfil"

# Página Explorar: POI cuja foto aparece na capa e POIs da secção "Imperdíveis"
POI_CAPA = 14                    # Torre de Belém
DESTAQUES = [449, 497, 24, 39]   # só usados se o MongoDB não estiver disponível
NUM_IMPERDIVEIS = 4              # Imperdíveis: os locais com melhor média
MIN_AVALIACOES = 20              # média só conta a partir de 20 avaliações

# Página de um local: raio da secção "Perto daqui" (consulta geográfica no MongoDB)
RAIO_PERTO_M = 2000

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


@st.cache_data(ttl=600, show_spinner=False)
def nome_utilizador(user_id: int) -> str:
    """Nome de quem escreveu uma avaliação (MySQL; guardado 10 minutos)."""
    mysql_repo = get_mysql()
    u = mysql_repo.obter_utilizador(user_id) if mysql_repo else None
    return u["nome"] if u else f"Utilizador {user_id}"

@st.cache_data(ttl=600, show_spinner=False)
def imperdiveis() -> list[dict]:
    """Imperdíveis: os locais com melhor média de avaliações (MongoDB), variando a cidade
    e a categoria (no máximo um de cada).
    A média vem do resumo guardado em cada POI (rating_summary), sem percorrer as reviews.
    Sem MongoDB, usa a lista fixa DESTAQUES. (Guardado 10 minutos.)"""
    melhores, disponivel = melhores_avaliados(min_avaliacoes=MIN_AVALIACOES, limite=60)
    mysql_repo = get_mysql()
    if disponivel and melhores and mysql_repo:
        media = {m["poi_id"]: m["rating_summary"]["average"] for m in melhores}
        detalhes = {p["id"]: p for p in mysql_repo.obter_pois_por_ids(list(media))}
        escolhidos, cidades, categorias = [], set(), set()
        for m in melhores:                      # já vêm da melhor para a pior média
            p = detalhes.get(m["poi_id"])
            if p and p["destino"] not in cidades and p["categoria"] not in categorias:
                cidades.add(p["destino"])
                categorias.add(p["categoria"])
                escolhidos.append({**p, "cidade": p["destino"], "origem": "mysql",
                                   "media": media[p["id"]]})
            if len(escolhidos) == NUM_IMPERDIVEIS:
                break
        if escolhidos:
            return escolhidos
    return [p for p in (obter_poi(i) for i in DESTAQUES) if p]



@st.cache_data(ttl=600, show_spinner=False)
def poi_fixo(poi_id: int) -> dict | None:
    """POIs da capa e dos destaques (guardados 10 minutos, para não ir ao MySQL a cada clique)."""
    return obter_poi(poi_id)


# ---------- ações dos botões ----------

def abrir_poi(poi_id: int) -> None:
    st.session_state.poi_id = poi_id


def voltar() -> None:
    st.session_state.poi_id = None
    st.session_state.ultima_visita = None


def sair() -> None:
    st.session_state.utilizador = None
    st.session_state.poi_id = None


def escolher_categoria(categoria: str) -> None:
    """Clique num quadrado de categoria: pesquisa essa categoria."""
    st.session_state.texto = categoria
    st.session_state.categoria = categoria
    st.session_state.pesquisar_agora = True


def limpar_pesquisa() -> None:
    st.session_state.resultados = []
    st.session_state.detetados = ""
    st.session_state.texto = ""
    st.session_state.categoria = "Todas"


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


def linha_info(p: dict, com_categoria: bool = True) -> str:
    """Categoria · cidade · preço."""
    partes = [p["categoria"], p["cidade"]] if com_categoria else [p["cidade"]]
    if p.get("preco_medio") is not None:
        preco = float(p["preco_medio"])
        partes.append("Gratuito" if preco == 0 else f"~{preco:.0f} €")
    return " · ".join(partes)


def mostrar_poi(p: dict, chave: str) -> None:
    """Cartão de um POI: foto à esquerda; chip da categoria, nome e dados à direita."""
    with st.container(border=True, key=f"cartao-{chave}-{p['id']}"):
        col_foto, col_texto = st.columns([2, 3], vertical_alignment="center")
        with col_foto:
            html(imagem_poi(p, altura=150))
        with col_texto:
            info = linha_info(p, com_categoria=False)
            if "score" in p:
                info += f" · semelhança {p['score']:.3f}"
            perto = distancia(p["distancia_m"]) if "distancia_m" in p else ""
            html(texto_poi(p, info, extra=perto))
            if p["origem"] == "qdrant":
                st.caption(":material/warning: Detalhes indisponíveis "
                           "(POI não encontrado no MySQL).")
            st.button("Ver detalhes", icon=":material/arrow_forward:", key=f"{chave}-{p['id']}",
                      on_click=abrir_poi, args=(p["id"],))


def botao_favorito(utilizador: dict | None, poi_id: int) -> None:
    """Guardar / remover dos favoritos (MySQL)."""
    if not utilizador:
        st.caption("Entra na tua conta para guardar este local nos favoritos.")
        return
    e_favorito = poi_id in obter_favoritos(utilizador["id"])
    if e_favorito:
        rotulo, icone, tipo = "Remover dos favoritos", ":material/heart_minus:", "secondary"
    else:
        rotulo, icone, tipo = "Guardar nos favoritos", ":material/favorite:", "primary"
    if st.button(rotulo, icon=icone, type=tipo, key=f"fav-{poi_id}"):
        erro = alternar_favorito(utilizador["id"], poi_id, guardar=not e_favorito)
        if erro:
            st.warning(erro)
        else:
            st.rerun()


# ---------- barra lateral: menu e conta ----------

def barra_lateral() -> dict | None:
    with st.sidebar:
        html(marca())
        st.radio("Página", [PAGINA_EXPLORAR, PAGINA_MAPA, PAGINA_PARA_TI, PAGINA_PERFIL],
                 key="pagina", on_change=voltar, label_visibility="collapsed")
        st.divider()

        utilizador = st.session_state.utilizador
        if utilizador:
            html(cartao_conta(utilizador))
            st.button("Sair", icon=":material/logout:", on_click=sair)
            return utilizador

        st.subheader(":material/account_circle: Conta")
        tab_entrar, tab_criar = st.tabs(["Entrar", "Criar conta"])
        with tab_entrar:
            with st.form("login"):
                email = st.text_input("Email", placeholder="utilizador1@exemplo.pt")
                if st.form_submit_button("Entrar", type="primary"):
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
                if st.form_submit_button("Criar conta", type="primary"):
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

    capa("Descobre Portugal",
         "Diz-nos o que te apetece, por palavras tuas, e encontramos o sítio certo.",
         poi_fixo(POI_CAPA), altura=400, com_pesquisa=True)

    # Caixa de pesquisa branca, por cima do fundo da capa
    with st.container(key="caixa-pesquisa"):
        with st.form("pesquisa", border=False):
            texto = st.text_input(
                "O que procuras?",
                placeholder="ex.: jantar de peixe em Lisboa",
                key="texto",
            )
            col1, col2, col3, col4 = st.columns([3, 3, 2, 2], vertical_alignment="bottom")
            cidade = col1.selectbox("Cidade", ["Todas"] + cidades, key="cidade")
            categoria = col2.selectbox("Categoria", ["Todas"] + categorias, key="categoria")
            limite = col3.number_input("Resultados", min_value=1, max_value=20, key="limite")
            pesquisar = col4.form_submit_button("Pesquisar", type="primary",
                                                icon=":material/search:",
                                                use_container_width=True)

    # Também pesquisa quando se clica num quadrado de categoria
    pesquisar = pesquisar or st.session_state.pop("pesquisar_agora", False)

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
        st.session_state.tempo_pesquisa = (time.perf_counter() - inicio) * 1000

        # Histórico (MongoDB): evento "search" com o texto, os resultados e os filtros
        if st.session_state.utilizador:
            registar_pesquisa(st.session_state.utilizador["id"], texto.strip(),
                              [p["id"] for p in st.session_state.resultados],
                              cidade=cidade_final, categoria=categoria_final)

        if not st.session_state.resultados:
            st.info("Nenhum POI encontrado com estes filtros.")

    resultados = st.session_state.resultados
    if resultados:
        col_titulo, col_limpar = st.columns([4, 1], vertical_alignment="bottom")
        with col_titulo:
            titulo_seccao("Resultados", f"{len(resultados)} locais · "
                          f"{st.session_state.get('tempo_pesquisa', 0):.0f} ms")
        col_limpar.button("Limpar pesquisa", icon=":material/close:", on_click=limpar_pesquisa,
                          use_container_width=True)
        if st.session_state.detetados:
            st.caption(f":material/filter_alt: Filtros detetados no texto: "
                       f"{st.session_state.detetados}")

        col_lista, col_mapa = st.columns([3, 2])
        with col_lista:
            for p in resultados:
                mostrar_poi(p, "pesquisa")
        with col_mapa:
            mapa_clicavel(resultados, "mapa-pesquisa")
        return

    # Sem pesquisa: categorias e locais imperdíveis
    titulo_seccao("Explorar por categoria", "Clica numa categoria")
    for linha in range(0, len(categorias), 6):        # 6 quadrados por linha
        colunas = st.columns(6)
        for j, c in enumerate(categorias[linha:linha + 6]):
            i = linha + j
            with colunas[j], st.container(key=f"clicavel-cat-{i}"):
                html(mosaico_categoria(c))
                st.button(c, key=f"cat-{i}", on_click=escolher_categoria, args=(c,))

    titulo_seccao("Imperdíveis", "Os locais mais bem avaliados pelos visitantes")
    destaques = imperdiveis()
    colunas = st.columns(NUM_IMPERDIVEIS)
    for coluna, p in zip(colunas, destaques):
        with coluna, st.container(key=f"clicavel-dest-{p['id']}"):
            html(destaque_poi(p))
            st.button("Abrir", key=f"dest-{p['id']}", on_click=abrir_poi, args=(p["id"],))


def na_cidade(cidade: str) -> str:
    """'no Porto', mas 'em Lisboa', 'em Braga'..."""
    return "no Porto" if cidade == "Porto" else f"em {cidade}"


def formulario_avaliacao(poi_id: int, utilizador: dict | None) -> None:
    """Estrelas e comentário do utilizador (cria ou atualiza a sua avaliação no MongoDB)."""
    if not utilizador:
        st.caption("Entra na tua conta para avaliar este local.")
        return
    minha, disponivel = review_do_utilizador(utilizador["id"], poi_id)
    if not disponivel:
        return
    with st.container(border=True, key=f"cartao-avaliar-{poi_id}"):
        st.markdown("**A tua avaliação**" if minha else "**Avalia este local**")
        with st.form(f"avaliacao-poi-{poi_id}", border=False):
            # st.feedback devolve 0 a 4 (posição da estrela), ou None se nada escolhido
            nota = st.feedback("stars", key=f"estrelas-{poi_id}",
                               default=minha["rating"] - 1 if minha and minha.get("rating")
                               else None)
            texto = st.text_area("Comentário (opcional)",
                                 value=minha.get("text", "") if minha else "",
                                 max_chars=5000, placeholder="Conta como foi a tua visita...")
            if st.form_submit_button("Guardar avaliação", type="primary", icon=":material/send:"):
                if nota is None:
                    st.error("Escolhe de 1 a 5 estrelas.")
                else:
                    # Sem comentário fica só a avaliação (estrelas): conta para a média,
                    # mas não aparece na lista de comentários (Polymorphic, ver nosql_cm.md)
                    erro = guardar_review(utilizador["id"], poi_id, nota + 1, texto.strip())
                    if erro:
                        st.error(erro)
                    else:
                        st.rerun()


def seccao_avaliacoes(poi_id: int, utilizador: dict | None) -> None:
    """Página de um local: média, comentários recentes e formulário (MongoDB)."""
    titulo_seccao("Avaliações", "classificações e comentários dos visitantes")
    resumo, disponivel = resumo_avaliacoes_poi(poi_id)
    if not disponivel:
        st.info("As avaliações aparecem quando o MongoDB estiver ligado.",
                icon=":material/cloud_off:")
        return
    resumo = resumo or {}
    media = resumo.get("rating_summary") or {}

    col_resumo, col_comentarios = st.columns([2, 3], gap="large")
    with col_resumo:
        html(media_avaliacoes(media.get("average"), media.get("count", 0)))
        formulario_avaliacao(poi_id, utilizador)
    with col_comentarios:
        # Os 5 comentários mais recentes vêm do próprio documento do POI (padrão Subset):
        # uma só leitura, sem consultar a coleção reviews.
        recentes = resumo.get("recent_reviews", [])
        if not recentes:
            st.caption("Ainda não há comentários para este local.")
        for r in recentes:
            html(comentario(r, nome_utilizador(r["user_id"])))
        total = resumo.get("review_count", 0)
        if total > len(recentes):
            with st.expander(f"Ver todos os comentários ({total})", icon=":material/forum:"):
                # Os mais antigos só existem na coleção reviews
                todos, _ = reviews_do_poi(poi_id, limit=50)   # só as que têm comentário
                for r in todos[len(recentes):]:
                    html(comentario(r, nome_utilizador(r["user_id"])))


def seccao_perto(poi: dict) -> None:
    """Página de um local: outros locais a menos de RAIO_PERTO_M metros (MongoDB, $near)."""
    coords = coordenadas([poi["id"]]).get(poi["id"])
    if not coords:
        return
    inicio = time.perf_counter()
    perto, disponivel = pois_perto(*coords, raio_m=RAIO_PERTO_M, limite=6, excluir_id=poi["id"])
    tempo = (time.perf_counter() - inicio) * 1000
    if not disponivel:
        return
    titulo_seccao("Perto daqui", f"até {RAIO_PERTO_M / 1000:.0f} km a pé · {tempo:.0f} ms")
    if not perto:
        st.caption(f"Não há outros locais a menos de {RAIO_PERTO_M / 1000:.0f} km.")
        return
    col_lista, col_mapa = st.columns([3, 2])
    with col_lista:
        for p in perto:          # já vêm ordenados do mais perto para o mais longe
            mostrar_poi(p, "perto")
    with col_mapa:
        mapa_clicavel([poi] + perto, "mapa-perto", destaque_id=poi["id"], altura=420)


def pagina_poi(poi_id: int, utilizador: dict | None) -> None:
    subir_ao_topo(poi_id)
    st.button("Voltar", icon=":material/arrow_back:", on_click=voltar)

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

    # Capa com a foto do local, e por baixo os dados e as outras fotos
    capa(poi["nome"], linha_info(poi), poi, altura=380)
    col_info, col_fotos = st.columns([3, 2], gap="large")
    with col_info:
        titulo_seccao("Sobre este local")
        if poi.get("morada"):
            st.markdown(f":material/location_on: {poi['morada']}")
        if poi.get("descricao"):
            st.write(poi["descricao"])
        if poi["origem"] == "qdrant":
            st.caption(":material/warning: Detalhes indisponíveis (POI não encontrado no MySQL).")
        botao_favorito(utilizador, poi_id)
    with col_fotos:
        titulo_seccao("Fotografias")
        outras_fotos_poi(poi)
        arredores_poi(poi)    # fotos tiradas ao lado (secção à parte)

    seccao_avaliacoes(poi_id, utilizador)   # MongoDB: média, comentários e formulário
    seccao_perto(poi)                       # MongoDB: consulta geográfica ($near)

    # Semelhantes na mesma cidade: lista e mapa lado a lado
    titulo_seccao(f"Também {na_cidade(poi['cidade'])}", f"semelhantes · {tempo:.0f} ms")
    col_lista, col_mapa = st.columns([3, 2])
    with col_lista:
        for p in nesta_cidade:
            mostrar_poi(p, "cidade")
    with col_mapa:
        # O POI (maior) e os semelhantes da mesma cidade
        mapa_clicavel([poi] + nesta_cidade, "mapa-poi", destaque_id=poi["id"], altura=420)

    # Semelhantes noutras cidades, em 2 colunas
    titulo_seccao("Noutros destinos", "parecidos, noutras cidades")
    colunas = st.columns(2)
    for i, p in enumerate(outros_destinos):
        with colunas[i % 2]:
            mostrar_poi(p, "outros")


def pagina_mapa() -> None:
    cabecalho("Mapa", "Todos os locais. Os pontos próximos juntam-se num círculo; "
              "aproxima o mapa ou clica no círculo para os separar.", "fa-map-location-dot")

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
            with st.container(border=True, key="cartao-mapa-selecionado"):
                html(imagem_poi(selecionado, altura=170))
                html(texto_poi(selecionado, linha_info(selecionado, com_categoria=False)))
                st.button("Ver detalhes", icon=":material/arrow_forward:",
                          key=f"mapa-geral-{selecionado['id']}", on_click=abrir_poi,
                          args=(selecionado["id"],), type="primary", use_container_width=True)
        else:
            st.info("Clica num ponto do mapa para veres o local aqui.",
                    icon=":material/touch_app:")


def pagina_para_ti(utilizador: dict | None) -> None:
    cabecalho("Para ti", "Sugestões personalizadas com base nos teus favoritos, avaliações, "
              "visitas e interesses.",
              "fa-wand-magic-sparkles")
    if not utilizador:
        st.info("Entra na tua conta (na barra lateral) para veres recomendações personalizadas.")
        return

    favoritos = pois_favoritos(utilizador["id"])
    with st.expander(f"Os teus favoritos ({len(favoritos)})", icon=":material/favorite:"):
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

    titulo_seccao(
        "Recomendados para ti",
        "com base nos favoritos, avaliações, visitas e interesses",
    )
    if not recomendacoes:
        if favoritos:
            st.info("Não encontrámos recomendações para esta cidade.")
        else:
            st.info("Ainda não há dados suficientes. Guarda favoritos, avalia locais ou "
                    "define interesses no perfil para receber recomendações.")
        return
    col_lista, col_mapa = st.columns([3, 2])
    with col_lista:
        for p in recomendacoes:
            mostrar_poi(p, "para-ti")
    with col_mapa:
        mapa_clicavel(recomendacoes, "mapa-para-ti")


TIPOS_EVENTO = {
    "favorito": ":material/favorite: Guardaste nos favoritos",
    "view": ":material/visibility: Visitaste",
    "review": ":material/star: Avaliaste",
    "rating": ":material/star: Avaliaste",
    "search": ":material/search: Pesquisaste",
}


def cartao_favorito(p: dict, utilizador: dict) -> None:
    """Cartão de um favorito: foto em cima, dados e botões em baixo."""
    with st.container(border=True, key=f"cartao-favorito-{p['id']}"):
        html(imagem_poi(p, altura=170))
        html(texto_poi(p, linha_info(p, com_categoria=False)))
        if p.get("data_adicionado"):
            st.caption(f"Guardado a {p['data_adicionado']:%d/%m/%Y}")
        col_ver, col_remover = st.columns(2)
        col_ver.button("Ver detalhes", key=f"perfil-ver-{p['id']}", on_click=abrir_poi,
                       args=(p["id"],), use_container_width=True)
        if col_remover.button("Remover", icon=":material/heart_minus:",
                              key=f"perfil-rem-{p['id']}", use_container_width=True):
            erro = alternar_favorito(utilizador["id"], p["id"], guardar=False)
            if erro:
                st.warning(erro)
            else:
                st.rerun()


def pagina_perfil(utilizador: dict | None) -> None:
    if not utilizador:
        cabecalho("Perfil", "A tua conta, os teus favoritos e a tua atividade.", "fa-user")
        st.info("Entra na tua conta (na barra lateral) para veres o teu perfil.")
        return

    favoritos = pois_favoritos(utilizador["id"])
    resumo = resumo_favoritos(favoritos)
    perfil_mongo, perfil_disponivel = preferencia_interesses(utilizador["id"])

    # Cabeçalho: dados da conta (MySQL) e números
    with st.container(border=True, key="cartao-perfil"):
        col_conta, col_numeros = st.columns([2, 3], vertical_alignment="center")
        with col_conta:
            html(cabecalho_perfil(utilizador))
        with col_numeros:
            top = resumo["categoria_top"]
            html(numeros([
                ("fa-heart", resumo["total"], "Favoritos"),
                ("fa-city", resumo["cidades"], "Cidades"),
                (ICONES.get(top, ICONE_OUTRO), top.capitalize() if top else "—",
                 "Categoria preferida"),
            ]))

    with st.expander("Preferências para recomendações", icon=":material/tune:"):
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
        [f":material/favorite: Favoritos ({resumo['total']})", ":material/history: Histórico",
         ":material/star: Avaliações"]
    )

    with tab_fav:
        if not favoritos:
            st.info("Ainda não tens favoritos. Guarda locais na página de cada local.",
                    icon=":material/favorite:")
        else:
            cidades = sorted({p["cidade"] for p in favoritos})
            col_filtro, _ = st.columns([1, 2])
            cidade = col_filtro.selectbox("Cidade", ["Todas"] + cidades, key="perfil_cidade")
            lista = [p for p in favoritos if cidade == "Todas" or p["cidade"] == cidade]
            colunas = st.columns(3)
            for i, p in enumerate(lista):
                with colunas[i % 3]:
                    cartao_favorito(p, utilizador)
            with st.expander("Ver favoritos no mapa", icon=":material/map:"):
                mapa_clicavel(lista, "mapa-perfil", altura=400)

    with tab_hist:
        eventos, com_mongo = historico(utilizador["id"])
        if not com_mongo:
            st.caption(":material/info: Por agora o histórico mostra os favoritos guardados "
                       "(MySQL). As visitas aos locais aparecem quando o MongoDB estiver ligado.")
        if not eventos:
            st.write("Ainda não há atividade.")
        for i, e in enumerate(eventos):
            if e["tipo"] == "search":   # pesquisa: não tem POI associado
                with st.container(border=True, key=f"cartao-historico-{i}"):
                    st.markdown(f"{TIPOS_EVENTO['search']} · «{e['query']}»")
                    st.caption(f"{e['quando']:%d/%m/%Y %H:%M}")
                continue
            p = e["poi"]
            with st.container(border=True, key=f"cartao-historico-{i}"):
                col_foto, col_texto, col_botao = st.columns([1, 5, 2],
                                                            vertical_alignment="center")
                with col_foto:
                    html(imagem_poi(p, altura=60))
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
            for i, avaliacao in enumerate(avaliacoes):
                poi = detalhes.get(avaliacao["poi_id"])
                with st.container(border=True, key=f"cartao-avaliacao-{i}"):
                    col_foto, col_texto, col_botao = st.columns([1, 5, 2],
                                                                vertical_alignment="center")
                    with col_foto:
                        if poi:
                            html(imagem_poi(poi, altura=80))
                    with col_texto:
                        nome = poi["nome"] if poi else f"POI {avaliacao['poi_id']}"
                        st.markdown(f"**{nome}**")
                        html(estrelas(avaliacao.get("rating")))
                        st.caption(f"Avaliado a {avaliacao['created_at']:%d/%m/%Y}")
                        if avaliacao.get("text"):   # avaliações só com estrelas não têm texto
                            st.write(avaliacao["text"])
                    with col_botao:
                        st.button("Abrir", key=f"aval-{i}-{avaliacao['poi_id']}",
                                  on_click=abrir_poi, args=(avaliacao["poi_id"],),
                                  use_container_width=True)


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