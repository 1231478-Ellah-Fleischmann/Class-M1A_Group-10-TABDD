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

### Consulta analisada

O cenário escolhido corresponde à consulta do histórico recente de interações de um utilizador. Esta operação é utilizada, por exemplo, para recuperar as últimas pesquisas e visualizações de pontos de interesse realizadas por um utilizador.

A consulta filtra os documentos pelo identificador do utilizador e ordena os resultados pela data da interação, da mais recente para a mais antiga, limitando o resultado aos 20 registos mais recentes.

```python
interactions = db.user_interactions.find(
    {"user_id": 1}
).sort(
    "timestamp", -1
).limit(20)
```

### Índice criado

Para otimizar esta consulta, foi criado um índice composto sobre os campos `user_id` e `timestamp`, respetivamente por ordem ascendente e descendente.

```python
db.user_interactions.create_index([
    ("user_id", 1),
    ("timestamp", -1)
])
```

A ordem dos campos é importante: o primeiro permite localizar as interações de um utilizador específico e o segundo permite obter os resultados já ordenados cronologicamente, evitando trabalho adicional de ordenação sempre que o índice é utilizado.

### Como foi medido

A avaliação foi realizada através do método `explain("executionStats")`, disponibilizado pelo MongoDB. Este método permite observar o plano de execução da consulta e recolher métricas sobre o trabalho realizado pelo motor da base de dados.

Foram analisadas as seguintes métricas:

- `executionTimeMillis`: tempo de execução da consulta, em milissegundos;
- `totalDocsExamined`: número de documentos examinados;
- `totalKeysExamined`: número de entradas do índice examinadas;
- `nReturned`: número de documentos devolvidos.

A comparação deve ser feita entre a execução sem utilização do índice e a execução com o índice composto. Para tornar a comparação explícita, pode utilizar-se `hint()` para forçar cada plano:

```python
# Execução sem utilização do índice
without_index = db.user_interactions.find(
    {"user_id": 1}
).sort(
    "timestamp", -1
).limit(20).hint("$natural").explain("executionStats")

# Execução com utilização do índice
with_index = db.user_interactions.find(
    {"user_id": 1}
).sort(
    "timestamp", -1
).limit(20).hint("user_id_1_timestamp_-1").explain("executionStats")
```

### Resultados

Os resultados devem ser preenchidos com os valores obtidos na execução dos testes:

| Métrica | Sem índice | Com índice |
|---|---:|---:|
| Tempo de execução (`executionTimeMillis`) | [valor] | [valor] |
| Documentos examinados (`totalDocsExamined`) | [valor] | [valor] |
| Entradas de índice examinadas (`totalKeysExamined`) | [valor] | [valor] |
| Documentos devolvidos (`nReturned`) | [valor] | [valor] |

### Explicação dos resultados

A utilização do índice composto permite ao MongoDB localizar diretamente as interações associadas ao utilizador e percorrê-las pela ordem temporal pretendida. Assim, evita, em condições normais, a leitura de todos os documentos da coleção e uma ordenação adicional dos resultados.

Espera-se, por isso, uma redução do número de documentos examinados e, dependendo do volume de dados e das condições de execução, uma melhoria do tempo de resposta. O impacto deve ser confirmado através dos resultados medidos.

### Caso em que o índice não traz benefício relevante

Foi também considerado o caso de uma consulta que pretende obter as 20 interações mais recentes de todos os utilizadores:

```python
recent_interactions = db.user_interactions.find(
    {}
).sort(
    "timestamp", -1
).limit(20)
```

O índice composto criado anteriormente não é adequado para esta consulta, porque começa pelo campo `user_id`, que não é utilizado como filtro. Consequentemente, não permite obter diretamente uma ordenação global por `timestamp`.

Neste cenário, o MongoDB poderá ter de examinar os documentos e executar uma operação de ordenação, pelo que o índice composto não deverá proporcionar um benefício relevante. Este comportamento deve ser confirmado através de `explain("executionStats")`.

Este exemplo demonstra que a criação de índices deve ter em conta os padrões reais de consulta da aplicação. Um índice pode melhorar significativamente determinadas operações, mas não ser útil para consultas com filtros ou ordenações diferentes.

### Considerações finais

O índice composto em `user_id` e `timestamp` foi escolhido por corresponder a uma operação frequente da aplicação: consultar o histórico recente de um utilizador. A sua utilidade deve ser avaliada através do número de documentos examinados, das entradas de índice percorridas e do tempo de execução.

Importa ainda considerar que os índices ocupam espaço adicional e introduzem algum custo nas operações de escrita, uma vez que têm de ser atualizados quando são inseridos, alterados ou removidos documentos.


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
