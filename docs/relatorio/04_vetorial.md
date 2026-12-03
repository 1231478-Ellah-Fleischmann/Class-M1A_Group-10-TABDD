# Base de dados vetorial — Qdrant

*Responsável: Inês*

## Modelo e decisões

**O que guarda.** Um vetor (embedding) por POI, que representa o significado do texto do POI, e um pequeno payload com campos de filtro. O Qdrant não é fonte de verdade de nenhum dado: é uma cópia derivada, que pode ser recalculada a partir dos dados do POI no MySQL.

**Como está organizada.** Uma coleção `pois`. Cada ponto tem como `id` o `poi.id` do MySQL, um vetor de 384 dimensões e o payload `nome`, `cidade` e `categoria`. Diagrama em [`qdrant_ponto.md`](qdrant_ponto.md). O texto que gera o vetor junta nome, categoria, cidade e descrição ("texto enriquecido").

**Relações.** Não há relações dentro do Qdrant. A ligação às outras bases faz-se só pelo identificador: o `id` do ponto é o `poi.id`, e os `poi_id` dos favoritos (MySQL) e dos ratings e eventos (MongoDB) servem como exemplos positivos e negativos nas recomendações.

**Operações principais.**
- Indexação: gerar os embeddings em lote e fazer `upsert`; recriar a coleção quando muda o modelo ou o formato do texto.
- Pesquisa semântica: converter a pergunta em vetor e devolver os k POIs mais próximos, com filtro opcional por cidade e categoria.
- Locais semelhantes (página do POI): pesquisa a partir do vetor do próprio POI, em dois blocos: "nesta cidade" (filtro pela cidade) e "noutros destinos" (exclui a cidade).
- Recomendação personalizada: positivos = favoritos e ratings ≥ 4; negativos = ratings ≤ 2; exclui POIs já vistos. Utilizador novo (cold start): pesquisa semântica com as categorias preferidas guardadas no MongoDB.
- Manutenção: `upsert` do ponto quando um POI muda e `delete` quando é apagado.

![Estrutura de um ponto da coleção pois](img/qdrant_ponto.png)
### Decisões de modelação e justificação

| Decisão | Justificação |
|---|---|
| Qdrant como base vetorial | Base dedicada a vetores, com filtros por payload durante a pesquisa, API de recomendação com exemplos positivos e negativos e cliente Python. Corre em Docker, num servidor virtual da cloud do DEI partilhado pelo grupo. |
| Modelo `intfloat/multilingual-e5-small` (384 dimensões) | Os dados e as pesquisas estão em português e inglês. É pequeno e corre em CPU. Numa experiência com 80 POIs e 50 pesquisas acertou no 1.º resultado em 37/50 e ficou no top 5 em 46/50. |
| Prefixos `query:` e `passage:` | O E5 foi treinado com estes prefixos; sem eles a qualidade desce. |
| Texto enriquecido (nome, categoria, cidade, descrição) | Pesquisas como "museu no Porto" passam a encontrar POIs pela categoria e pela cidade, e não só pela descrição. |
| Distância do cosseno | Mede a semelhança de significado independentemente do tamanho do vetor; é a métrica para que o E5 foi treinado. |
| `id` do ponto = `poi.id` | Não é preciso uma tabela de correspondência; o Qdrant aceita inteiros de 64 bits, compatíveis com `BIGINT UNSIGNED`. |
| Payload mínimo com índices `KEYWORD` em `cidade` e `categoria` | Filtrar na própria pesquisa vetorial, sem ir ao MySQL. É a única duplicação de dados (controlada). |
| Estratégia `best_score` nas recomendações personalizadas | Com `average_vector`, um utilizador com dois gostos diferentes (ex.: praias e museus) recebia resultados "a meio caminho" que não correspondiam a nenhum dos gostos; `best_score` respeita cada gosto. |
| Ordenar por ranking e não usar um limiar fixo de semelhança | Os scores do E5 ficam muito próximos (cerca de 0,85 a 0,92), por isso um limiar fixo não separa bem resultados bons de maus. |

### Desempenho

- Índice HNSW (o padrão do Qdrant): pesquisa aproximada que não compara a pergunta com todos os vetores.
- Os índices de payload permitem aplicar os filtros durante a pesquisa, em vez de filtrar depois e perder resultados.
- Cada vetor ocupa cerca de 1,5 KB (384 × 4 bytes); 10 000 POIs ocupam cerca de 15 MB de vetores.
- O passo mais lento é calcular o embedding da pergunta; o modelo é carregado uma única vez.

### Escalabilidade

O número de POIs cresce devagar, ao contrário dos ratings e dos eventos. Se fosse preciso, o Qdrant suporta modo distribuído (shards e réplicas) e quantização para reduzir a memória.

### Consistência

Não há transações entre o Qdrant e o MySQL: a aplicação faz o `upsert` ou o `delete` do ponto quando o POI muda. Se as duas bases ficarem diferentes, basta reindexar, porque os dados do Qdrant são derivados.

### Manutenção

O servidor corre em Docker (qdrant/qdrant:v1.20.0, com volume para os dados e reinício automático) num servidor virtual do DEI. A indexação é um script que se pode repetir (`--recriar`). Mudar de modelo obriga a reindexar todos os POIs, porque muda o espaço vetorial e pode mudar a dimensão.

## Implementação

- **Servidor:** Qdrant 1.20.0 em Docker num servidor virtual da cloud privada do DEI (template "Ubuntu 24.04 with Docker"), com volume para os dados e `--restart unless-stopped`. O acesso externo passa pelo gateway do DEI, em HTTPS, e exige uma chave de API. Os três membros usam o mesmo servidor; um Qdrant local em Docker serve de alternativa.
- **Configuração:** endereço, porta, chave, HTTPS, coleção e modelo são lidos do `.env` (variáveis `VECTOR_*` e `EMBEDDING_MODEL`). A chave não vai para o repositório.
- **Acesso a dados:** `app/repositories/vector/qdrant_repository.py` cria a coleção (cosseno, 384 dimensões, índices `KEYWORD` em `cidade` e `categoria`) e faz `upsert`, `delete`, pesquisa com filtro e recomendação. O cliente é criado uma vez e reutilizado: abrir uma ligação HTTPS nova em cada pesquisa tornava a aplicação lenta.
- **Embeddings:** `app/services/embeddings.py` carrega o modelo uma só vez e junta os prefixos `passage:` (POIs) e `query:` (pesquisas).
- **Indexação:** `app/services/poi_indexing.py` lê `data/pois.json` (585 POIs, com os mesmos ids do MySQL), constrói o texto enriquecido, gera os embeddings em lote e envia-os em lotes de 100. Com `--recriar`, a coleção é apagada e recriada. Como os pontos só têm dados derivados, reindexar é seguro.
- **Sincronização:** `sync_poi` recalcula o vetor de um POI criado ou alterado e faz `upsert`; `remove_poi` apaga o ponto. Foi testado com um POI temporário: 585 → 586 → 586 (alteração) → 585 pontos.
- **Serviços que usam o Qdrant:** `semantic_search.py` (pesquisa), `recommendations.py` (semelhantes e personalizadas), `pois_service.py` (junta os ids do Qdrant aos dados do MySQL, pela ordem do Qdrant) e `perfil_service.py` (página "Para ti").

### Pesquisa híbrida (regras + vetores)

Nos testes da aplicação, frases como "jantar de peixe em Lisboa" devolviam locais de outras cidades: o nome da cidade pesa pouco no vetor. Por isso, antes da pesquisa, `interpretar_pesquisa` procura no texto:

- uma cidade do dataset, que passa a filtro e sai do texto;
- uma localidade próxima (por exemplo, Matosinhos), que filtra pela cidade mais próxima (Porto) e fica no texto, para o vetor preferir os locais dessa localidade;
- uma categoria, através de sinónimos ("jantar" → restaurante), usada só quando é a única detetada, para evitar ambiguidades.

O filtro de payload trata o que tem de ser exato e o vetor trata o significado. A aplicação mostra ao utilizador os filtros que foram detetados.

## Queries principais

```python
# 1. Pesquisa semântica com filtro (Explorar)
client.query_points("pois", query=embed_query(texto), limit=10,
    query_filter=Filter(must=[
        FieldCondition(key="cidade", match=MatchValue(value="Porto")),
        FieldCondition(key="categoria", match=MatchValue(value="museu"))]))

# 2. Semelhantes "nesta cidade" (página do POI): usa o vetor já guardado do próprio POI
client.query_points("pois", limit=4,
    query=RecommendQuery(recommend=RecommendInput(positive=[poi_id])),
    query_filter=Filter(
        must=[FieldCondition(key="cidade", match=MatchValue(value=cidade))],
        must_not=[HasIdCondition(has_id=[poi_id])]))

# 3. Semelhantes "noutros destinos": igual, com a cidade em must_not

# 4. Para ti: positivos = favoritos (MySQL) + ratings >= 4 (MongoDB);
#    negativos = ratings <= 2 (MongoDB); exclui os POIs já vistos (MongoDB)
client.query_points("pois", limit=8,
    query=RecommendQuery(recommend=RecommendInput(
        positive=positivos, negative=negativos,
        strategy=RecommendStrategy.BEST_SCORE)),
    query_filter=Filter(must_not=[HasIdCondition(has_id=positivos + negativos + vistos)]))

# 5. Cold start (sem favoritos nem ratings): pesquisa com os interesses do perfil MongoDB
semantic_search("Locais de interesse: museu, praia", limit=8)

# 6. Manutenção
client.upsert("pois", points=[PointStruct(id=poi_id, vector=vetor, payload={...})])
client.delete("pois", points_selector=[poi_id])
```

## Avaliação e limitações

- **Escolha do modelo:** com 80 POIs e 50 pesquisas de teste (`benchmarks/experiencia_modelos.py`), o E5 acertou no 1.º resultado em 37/50 e ficou no top 5 em 46/50.
- **Scores próximos:** os resultados ficam entre cerca de 0,83 e 0,92, por isso a aplicação ordena por ranking e não corta por limiar.
- **Limites observados na aplicação:**
  - "jantar de peixe" em Lisboa devolveu os Pastéis de Belém em 4.º lugar;
  - "sítio calmo com crianças" devolveu atividades de caiaque e paddle;
  - nos semelhantes, o nome pesa no texto enriquecido (um nome parecido aproxima locais diferentes).

  O modelo capta o tema geral da frase, mas não negações nem pormenores, o que justifica a pesquisa híbrida.
- **Fonte dos dados indexados:** a indexação lê `data/pois.json`, o mesmo ficheiro que carrega o MySQL, e não o próprio MySQL. Numa versão em produção, a indexação leria do MySQL, que é a fonte de verdade.
- O desempenho e os índices estão analisados no capítulo de índices (cenário Qdrant).
