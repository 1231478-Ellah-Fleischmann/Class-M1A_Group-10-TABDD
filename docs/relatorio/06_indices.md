# Análise de índices

*Responsáveis: cada membro, na sua base*

Para cada cenário: a consulta, o índice criado, como foi medido, os resultados e a explicação. Incluir um caso em que o índice não traz benefício relevante.

## Cenário relacional (MySQL)

**Como medimos.** O script `benchmarks/indices_mysql.py` corre cada consulta em duas versões. Nos cenários 1 e 2, "sem índice" usa `IGNORE INDEX`, que impede o MySQL de usar aquele índice sem alterar o esquema. O plano vem do `EXPLAIN` e o tempo do `EXPLAIN ANALYZE`, medido dentro do servidor (para não incluir a rede), em média de 20 execuções. Dados: 585 POIs, 2000 utilizadores e 29 922 favoritos (sintéticos, gerados por `data/carregar_mysql.py`).

| Cenário | Versão | Acesso | Índice | Linhas (estim.) | Tempo médio |
|---|---|---|---|---|---|
| 1. Quem guardou o POI 5 (`favorito`, ~30 000 linhas) | com índice | `ref` | `ix_favorito_poi` | 51 | 0,07 ms |
| | sem índice | `index` | `PRIMARY` | 29 719 | 31,33 ms |
| 2. Museus do Porto (`poi`, 585 linhas) | com índice | `ref` | `ix_poi_destino_categoria` | 8 | 0,08 ms |
| | sem índice | `ref` | `fk_poi_categoria` | 63 | 0,32 ms |
| 3. Ordem das colunas em `(destino_id, categoria_id)` | só 1.ª coluna | `ref` | `ix_poi_destino_categoria` | 52 | 0,28 ms |
| | só 2.ª coluna | `ALL` | — | 575 | 0,67 ms |

![Tempo de execução com e sem índice no MySQL](img/indices_mysql.png)

Os tempos variam entre execuções, porque o servidor do DEI é partilhado; os planos e o número de linhas lidas mantiveram-se iguais em todas as execuções.

**Cenário 1: o índice compensa.** A tabela `favorito` tem volume e o filtro por `poi_id` é seletivo. Com o índice secundário na chave estrangeira, o MySQL vai direto às linhas desse POI (`ref`). Sem ele, percorre a chave primária inteira (`index`), porque a chave `(utilizador_id, poi_id)` começa por `utilizador_id` e não serve para procurar só por `poi_id`. A consulta fica muito mais lenta e lê centenas de vezes mais linhas (cerca de 29 700 contra 51).

**Cenário 2: o índice não traz benefício relevante.** Com apenas 585 linhas, qualquer leitura é imediata e a diferença é de centésimas de milissegundo. Além disso, sem o índice composto o MySQL usou outro índice que já existia (o da chave estrangeira de `categoria_id`). Em tabelas pequenas, um índice adicional custa espaço e tempo nas escritas sem ganho nas leituras.

**Cenário 3: a ordem das colunas importa.** O índice `(destino_id, categoria_id)` está ordenado primeiro por `destino_id`. Uma pesquisa só por `destino_id` usa o índice (`ref`); uma pesquisa só por `categoria_id` não o consegue usar, e o MySQL lê a tabela inteira (`ALL`), mesmo com `FORCE INDEX`. Com 585 linhas, a diferença de tempo continua pequena (décimas de milissegundo); o que muda é o plano: 52 linhas lidas pelo índice contra a tabela inteira.

**Conclusão.** Os índices compensam quando a tabela tem volume e o filtro é seletivo, e só servem se a consulta usar as primeiras colunas do índice. Em tabelas pequenas, o ganho é desprezável.

## Cenário NoSQL (MongoDB)

### Dados e método

- Collection `user_interactions` com **320 000 eventos** de 5 000 utilizadores, gerados por `data/generate_mongo_data.py` (base separada `smart_tourism_bench` no MongoDB Atlas, versão 8.0). A atividade segue uma distribuição de cauda longa: o utilizador mais ativo tem 47 767 eventos e o utilizador mediano tem 14. Os tipos de evento são 55% `view`, 35% `search` e 10% outros, distribuídos pelos últimos 365 dias.
- Script: `benchmarks/mongodb_indices.py`; resultados completos em `benchmarks/resultados/mongodb_2026-11-17.md`.
- Reprodução: os dados foram gerados com `python -m data.generate_mongo_data --database smart_tourism_bench --users 5000 --interactions 300000 --reviews 20000` (seed 42; os 20 000 eventos `review` somam-se às 300 000 interações, daí os 320 000) e o benchmark corrido com `python -m benchmarks.mongodb_indices --database smart_tourism_bench`. A base de benchmark é separada da base da aplicação (`smart_tourism`, com 2 000 utilizadores, iguais aos do MySQL), para as medições não interferirem com os dados usados na demonstração.
- Para cada consulta foi usado `explain("executionStats")`, forçando o plano com `hint()`: `[("$natural", 1)]` obriga a um COLLSCAN (equivalente a não ter índice) e o nome do índice obriga a usá-lo. Assim, a mesma consulta é comparada sem apagar e recriar índices.
- Métricas: `executionTimeMillis` (mediana de 5 execuções, porque o Atlas partilhado tem ruído), `totalKeysExamined`, `totalDocsExamined`, `nReturned` e a forma do plano.

### C1 — Histórico recente de um utilizador (o índice ajuda muito)

Funcionalidade: página "a minha atividade" do perfil.

```python
db.user_interactions.find({"user_id": U}).sort("timestamp", -1).limit(20)
```

Índice: `{user_id: 1, timestamp: -1}`. Foi ainda comparado com um índice só em `user_id`, para mostrar porque é que a ordem dos campos importa.

Utilizador muito ativo (47 767 eventos):

| Variante | Plano | Tempo (ms) | Chaves examinadas | Docs examinados | Devolvidos |
|---|---|---:|---:|---:|---:|
| sem índice | `SORT > COLLSCAN` | 232 | 0 | 320 000 | 20 |
| índice só em `user_id` | `SORT > FETCH > IXSCAN` | 101 | 47 767 | 47 767 | 20 |
| índice `(user_id, timestamp)` | `LIMIT > FETCH > IXSCAN` | 0 | 20 | 20 | 20 |

Utilizador típico (14 eventos):

| Variante | Plano | Tempo (ms) | Chaves examinadas | Docs examinados | Devolvidos |
|---|---|---:|---:|---:|---:|
| sem índice | `SORT > COLLSCAN` | 206 | 0 | 320 000 | 14 |
| índice só em `user_id` | `SORT > FETCH > IXSCAN` | 0 | 14 | 14 | 14 |
| índice `(user_id, timestamp)` | `LIMIT > FETCH > IXSCAN` | 0 | 14 | 14 | 14 |

**Explicação.**
- Sem índice, o MongoDB lê os 320 000 documentos e ordena em memória os do utilizador. O custo é o mesmo para qualquer utilizador, por isso cresce com a collection e não com o resultado.
- O índice só em `user_id` resolve o filtro, mas não a ordenação. Para o utilizador muito ativo, o MongoDB tem de ler as 47 767 entradas e os respetivos documentos e ordená-los (`SORT`) para ficar só com 20. O ganho existe (cerca de 2×), mas é pequeno.
- O índice composto segue a regra ESR (igualdade em `user_id`, ordenação em `timestamp`). As entradas de um utilizador já estão ordenadas por data dentro do índice, por isso o MongoDB lê exatamente 20 entradas e pára (`LIMIT` sem `SORT`). A rácio docs examinados/devolvidos é 1, que é o ideal.
- Para o utilizador típico, os dois índices são equivalentes: com 14 eventos a ordenação em memória é trivial. **A diferença entre os dois índices só aparece quando o filtro devolve muitos documentos**, e é por isso que o caso do utilizador muito ativo foi incluído.

### C2 — Visualizações dos últimos 7 dias (o índice ajuda)

Funcionalidade: POIs populares (`most_viewed_pois`), usados no cold start das recomendações.

```python
db.user_interactions.find({"event_type": "view", "timestamp": {"$gte": agora - 7 dias}})
```

Índice: `{event_type: 1, timestamp: -1}`.

| Variante | Plano | Tempo (ms) | Chaves examinadas | Docs examinados | Devolvidos |
|---|---|---:|---:|---:|---:|
| sem índice | `COLLSCAN` | 236 | 0 | 320 000 | 3 162 |
| índice `(event_type, timestamp)` | `FETCH > IXSCAN` | 8 | 3 162 | 3 162 | 3 162 |

A agregação completa (`$match` + `$group` + `$sort` + `$limit`), medida no cliente e com a rede incluída, passou de 229 ms para 57 ms.

**Explicação.** A combinação de tipo (`view`) com intervalo de 7 dias é muito seletiva: apenas cerca de 1% da collection. O índice permite ir diretamente ao intervalo `[view, agora-7d .. agora]` e ler apenas esses documentos. A igualdade fica antes do intervalo (ESR). Com a ordem inversa `(timestamp, event_type)`, o índice percorreria também os eventos `search` dos mesmos 7 dias.

### C3 — Todas as pesquisas: filtro pouco seletivo (o índice não ajuda e chega a piorar)

Funcionalidade: análise das pesquisas feitas na plataforma (por exemplo, exportar as queries).

```python
db.user_interactions.find({"event_type": "search"}, {"context.query": 1})
```

O filtro devolve 104 616 de 320 000 documentos (**33%**).

| Variante | Plano | Tempo (ms) | Chaves examinadas | Docs examinados | Devolvidos |
|---|---|---:|---:|---:|---:|
| sem índice | `COLLSCAN` | 294 | 0 | 320 000 | 104 616 |
| índice `(event_type, timestamp)` | `FETCH > IXSCAN` | **373** | 104 616 | 104 616 | 104 616 |

**Explicação.**
- O índice reduz os documentos examinados para um terço, mas o tempo **aumenta cerca de 25%**.
- Com o índice, cada uma das 104 616 entradas obriga a ir buscar o documento correspondente (`FETCH`) a uma posição dispersa no armazenamento: são acessos aleatórios, mais leituras de páginas e duas estruturas percorridas. O COLLSCAN lê a collection sequencialmente, de uma só vez, e descarta os documentos que não interessam, o que é barato.
- Quando uma fração grande da collection é devolvida (regra prática: mais de 10–30%), o índice deixa de compensar. Também não é *covered query*: o campo projetado (`context.query`) não está no índice, por isso o `FETCH` é inevitável.
- **O otimizador escolhe mesmo assim o índice** (sem `hint`, o plano é `FETCH > IXSCAN`). O MongoDB escolhe o plano com uma "corrida" curta entre candidatos, avaliando os primeiros resultados, e não estima o custo total. Neste tipo de consulta isso leva a uma escolha pior. Se esta consulta fosse frequente, valeria a pena forçar `hint({"$natural": 1})`.

### C4 — Custo dos índices

| Índice em `user_interactions` | Tamanho (MB) |
|---|---:|
| `_id_` | 9,2 |
| `event_id_1` (único, UUID) | 14,4 |
| `user_id_1_timestamp_-1` | 3,9 |
| `event_type_1_timestamp_-1` | 3,7 |
| dados da collection | 61,3 |

- Os índices somam 31 MB, cerca de metade do tamanho dos dados. O mais caro é o de `event_id`: as chaves são UUIDs de 36 caracteres e aleatórios, que comprimem mal. Os índices compostos são pequenos porque o WiredTiger comprime os prefixos repetidos (`user_id`, `event_type`).
- O índice `event_id` só existe para garantir idempotência (não registar o mesmo evento duas vezes). É um compromisso consciente entre espaço e garantia de unicidade.
- Cada inserção tem de atualizar 4 árvores B em vez de 1. No Atlas, a medição da escrita no cliente (5 000 inserções em lotes de 1 000) foi dominada pela latência de rede e a diferença ficou dentro do ruído (12,8 s sem índices secundários e 7,5 s com eles). Por isso não se tiram conclusões quantitativas sobre o custo de escrita. Esta limitação é assinalada no relatório.

### Conclusões do cenário NoSQL

1. Um índice é muito eficaz quando o filtro é **seletivo** e o índice cobre **também a ordenação** (C1 e C2): o trabalho passa a ser proporcional ao resultado e não ao tamanho da collection.
2. A **ordem dos campos** num índice composto (ESR) decide se a ordenação é feita pelo índice ou em memória (C1, comparação com o índice só em `user_id`).
3. Com filtros **pouco seletivos**, o índice não ajuda e pode piorar, porque os acessos aleatórios (`FETCH`) custam mais do que uma leitura sequencial (C3). O otimizador nem sempre o deteta.
4. Os índices têm **custo de espaço e de escrita** (C4). Por isso só foram criados para as consultas frequentes da aplicação.

## Cenário vetorial (Qdrant)
**Consulta analisada.** Pesquisa semântica (top 10) com filtro no payload, como a que a aplicação faz quando o utilizador escreve uma frase e escolhe uma cidade e/ou categoria. O índice analisado é o **índice de payload** do tipo `KEYWORD` nos campos `cidade` e `categoria` (`create_payload_index`), que no Qdrant faz o papel de um índice secundário. O índice vetorial (HNSW) existe nas duas coleções.

**Como medimos.** Com apenas 585 POIs, qualquer pesquisa é instantânea e não mostra diferenças. Por isso, o script `benchmarks/qdrant_indices_preparar.py` cria duas coleções iguais com 50 000 pontos sintéticos (vetores E5 dos 80 POIs de teste com ruído, categoria herdada e cidade sorteada com pesos, Lisboa 25 %… Aveiro 2 %, semente 42): `bench_sem_indice` e `bench_com_indice` (com os índices de payload criados antes da inserção). O script `benchmarks/qdrant_indices_medir.py` corre 50 pesquisas × 5 repetições em três filtros, em modo HNSW e em modo exato (`exact=True`, força bruta, que serve de referência para o recall). O tempo é o reportado pelo servidor (campo `time`, sem rede) e o **plano escolhido** é lido dos contadores do endpoint `/telemetry` antes e depois de cada série, o equivalente ao `EXPLAIN`. Os valores são a mediana de três execuções (`benchmarks/resultados/qdrant_indices_2026-11-11_*.txt`), muito estáveis entre si.

| Filtro | Pontos que cumprem | Coleção | Plano escolhido | Tempo (HNSW) | Tempo (exato) | Recall@10 |
|---|---:|---|---|---:|---:|---:|
| Sem filtro | 50 000 | sem índice | `unfiltered_hnsw` | 1,95 ms | 4,29 ms | 0,982 |
| | | com índice | `unfiltered_hnsw` | 2,60 ms | 4,33 ms | 0,982 |
| `cidade = Lisboa` (pouco seletivo) | 12 433 (25 %) | sem índice | percorre o payload de todos os pontos | 10,03 ms | 10,03 ms | 1,000 |
| | | com índice | `filtered_small_cardinality` | 2,16 ms | 2,15 ms | 1,000 |
| `cidade = Aveiro` e `categoria = bar` (muito seletivo) | 23 (0,05 %) | sem índice | percorre o payload de todos os pontos | 9,57 ms | 9,46 ms | 1,000 |
| | | com índice | `filtered_small_cardinality` | 0,88 ms | 0,88 ms | 1,000 |

**Com filtro, o índice de payload compensa.** Sem índice, o Qdrant tem de ler o payload de todos os pontos para saber quais cumprem o filtro, o equivalente a um `COLLSCAN` no MongoDB ou a um `ALL` no MySQL. Com o índice, obtém logo a lista de pontos da cidade/categoria e só calcula a semelhança para esses. O ganho foi de 4,6× em Lisboa e de 10,9× em Aveiro + bar: quanto mais seletivo é o filtro, maior é o ganho, porque sobram menos pontos para comparar.

**O planeador do Qdrant escolhe com base na cardinalidade.** Com filtro, o Qdrant escolheu sempre `filtered_small_cardinality`, ou seja, uma pesquisa exata sobre o subconjunto filtrado em vez do HNSW, mesmo em Lisboa. Os dados estão divididos em 8 segmentos e, em cada um, Lisboa tem cerca de 1 550 pontos, abaixo do limite (`full_scan_threshold`) a partir do qual compensaria usar o grafo. Por isso, com filtro, os tempos HNSW e exato são iguais e o recall é 1,0. É o mesmo raciocínio de um otimizador baseado em custo: a estimativa de quantos pontos cumprem o filtro decide o plano.

**Caso sem benefício relevante: pesquisa sem filtro.** Sem filtro, o índice de payload não é usado e os tempos são praticamente iguais (até ligeiramente piores na coleção com índice, que nesta construção ficou com 3 segmentos sem HNSW). Aqui o que importa é o índice vetorial: o HNSW é cerca de 2× mais rápido do que a força bruta, em troca de um recall de 0,982 (perde-se em média 1 resultado em cada 50). Da mesma forma, na coleção real de 585 POIs nenhum dos índices traz ganho visível: com tão poucos pontos, a pesquisa exata já é imediata.

**Custos.** A coleção com índices de payload demorou mais a construir (23,1 s contra 17,5 s, numa das execuções), porque cada inserção também atualiza os índices, e estes ocupam memória. Também foi preciso baixar o `indexing_threshold` (para 1000 KB): com o valor por defeito, os segmentos de ~9,6 MB ficavam sem HNSW e a pesquisa era feita por força bruta.

**Conclusão.** Na aplicação, criamos índices de payload apenas nos campos usados em filtros (`cidade` e `categoria`), não no `nome` nem na descrição. Os dados são sintéticos para conseguir volume. O objetivo é comparar planos e ordens de grandeza, não prever tempos reais.
