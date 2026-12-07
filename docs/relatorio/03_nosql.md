# Base de dados NoSQL — MongoDB

*Responsável: Francisca*

## Modelo e decisões

**O que guarda.** Os dados dos utilizadores que têm estrutura flexível ou crescem sem limite (preferências e histórico de atividade), as avaliações e comentários dos POIs e a localização dos POIs. Depois do feedback da Parte I, o MongoDB passou a ser a fonte de verdade dos ratings, dos comentários e das coordenadas. O MySQL mantém os dados estruturados dos POIs (nome, morada, descrição), as contas e os favoritos.

**Como está organizada.** Quatro collections:

- `user_profiles`: um documento por utilizador, com as preferências.
- `user_interactions`: um documento por evento (pesquisa, visualização, favorito, rating, review, ...). Só recebe inserções.
- `reviews`: todas as avaliações, com o rating, o comentário (opcional) e as respostas embutidas.
- `pois`: um documento por POI, com a localização GeoJSON, a média e as contagens pré-calculadas e as cinco reviews mais recentes.

![Diagrama de collections do MongoDB](img/nosql_cm.png)

**Dados.** A base da aplicação (`smart_tourism`, MongoDB Atlas 8.0) tem 2 000 perfis, 320 000 eventos, 20 000 avaliações e 585 POIs, num total de 68 MB de dados e 34 MB de índices. Os utilizadores têm os mesmos ids (1 a 2 000) que no MySQL e os POIs os mesmos ids que no MySQL e no Qdrant. Os dados são sintéticos (`data/generate_mongo_data.py`, semente fixa): a atividade segue uma distribuição de cauda longa (poucos utilizadores muito ativos), as visualizações e pesquisas favorecem as categorias de interesse de cada perfil e o texto das reviews é coerente com a nota.

**Estrutura de `user_profiles`:**

| Campo | Tipo | Descrição |
|---|---|---|
| `user_id` | Long (único) | Referência lógica a `utilizador.id` no MySQL |
| `interests` | Array de Strings | Categorias de interesse, com os mesmos nomes de `categoria.nome` do MySQL |
| `travel_style` | String | Estilo de viagem preferido |
| `budget_level` | String | `low`, `medium` ou `high` |
| `preferred_activities` | Array de Strings | Atividades preferidas |
| `created_at` / `updated_at` | Date | Criação e última alteração |

**Estrutura de `user_interactions`:**

| Campo | Tipo | Descrição |
|---|---|---|
| `event_id` | String (UUID, único) | Identificador do evento, gerado pela aplicação |
| `user_id` | Long | Referência lógica a `utilizador.id` |
| `event_type` | String | `search`, `view`, `favorite_add`, `favorite_remove`, `rating`, `review`, `profile_update` |
| `context` | Document | Varia com o tipo: `{query, result_poi_ids, filters}` numa pesquisa, `{poi_id, source}` numa visualização, ... |
| `timestamp` | Date | Momento do evento (UTC) |

**Estrutura de `reviews`:**

| Campo | Tipo | Descrição |
|---|---|---|
| `user_id`, `poi_id` | Long | Autor e POI (par único) |
| `rating` | Inteiro 1–5 | Classificação dada pelo autor |
| `title`, `text` | String | Título e comentário, ambos opcionais (1 a 5000 caracteres); sem `text` é uma avaliação só com estrelas |
| `tags` | Array de Strings | Etiquetas livres |
| `language` | String | Idioma |
| `replies` | Array de `{user_id, text, created_at}` | Respostas embutidas, no máximo 50 |
| `reply_count` | Int | Número de respostas (impõe o limite) |
| `created_at` / `updated_at` | Date | Criação e última edição |

**Estrutura de `pois`:**

| Campo | Tipo | Descrição |
|---|---|---|
| `poi_id` | Long (único) | Referência lógica a `poi.id` no MySQL |
| `location` | GeoJSON `Point` | `[longitude, latitude]`, com índice `2dsphere` |
| `rating_summary` | `{average, count, sum}` | Média, número e soma dos ratings, pré-calculados (Computed) |
| `review_count` | Int | Número de avaliações com comentário |
| `recent_reviews` | Array (máx. 5) | Cópia resumida das 5 avaliações com comentário mais recentes: autor, rating, texto (até 280 caracteres) e data (Subset) |
| `updated_at` | Date | Última atualização |

**Relações.** `user_id` e `poi_id` são referências lógicas aos ids canónicos do MySQL, não chaves estrangeiras: a integridade entre bases é garantida pelos serviços. Um utilizador tem no máximo um perfil e uma avaliação por POI (índice único). A collection `reviews` guarda todas as avaliações e `pois` guarda o subset recente e os valores pré-calculados.

**Operações principais.**

- Leituras: perfil; histórico paginado e filtrável por tipo; POIs já vistos; pesquisas recentes; documento do POI (média, contagens e 5 comentários); todos os comentários de um POI (paginados); avaliações de um utilizador; POIs mais bem avaliados; agregações de popularidade.
- Escritas: criar e atualizar perfis (upsert); registar pesquisas e visualizações; criar, editar e apagar avaliações (só o autor), atualizando o documento do POI; guardar a localização GeoJSON.
- Geoespacial: POIs a menos de uma distância, ordenados do mais perto para o mais longe (`$near` sobre o índice `2dsphere`).

### Decisões de modelação e justificação

| Decisão | Justificação |
|---|---|
| Quatro collections separadas | Ciclos de vida diferentes: perfis pequenos e atualizados; histórico só com inserções; todas as avaliações; documentos de POI para leituras rápidas e pesquisa geoespacial |
| Um documento por evento (e não um array no perfil) | O histórico cresce sem limite; um array no perfil aproximar-se-ia dos 16 MB do BSON e cada evento reescreveria o perfil |
| `context` com conteúdo variável | Polymorphic: campos comuns e indexados no topo, campos específicos do tipo de evento em `context` |
| Ratings e comentários juntos em `reviews`, com comentário opcional | Polymorphic: avaliações só com estrelas e avaliações com comentário na mesma collection; um só índice único garante uma avaliação por utilizador e POI |
| 5 avaliações recentes copiadas para `pois` | Subset: a página do POI mostra os 5 comentários mais recentes com uma só leitura; as restantes ficam só em `reviews` |
| Média, soma e contagens pré-calculadas em `pois` | Computed: são lidas em cada página e na lista "Imperdíveis" e mudam pouco; atualizá-las com `$inc` em cada avaliação é mais barato do que agregar as avaliações em cada leitura |
| Guardar a soma dos ratings, e não só a média | Permite atualizar a média com `$inc` sem reler as avaliações e sem perder precisão |
| Respostas embutidas na review, com limite de 50 | São sempre lidas com a review; o limite evita documentos a crescer sem controlo |
| `interests` com os nomes das categorias do MySQL | O mesmo vocabulário do payload do Qdrant, para o cold start das recomendações funcionar sem tradução |
| Coordenadas GeoJSON em `pois` | Ativa consultas geoespaciais com `2dsphere` (a ordem é `[longitude, latitude]`) |
| `event_id` UUID gerado pela aplicação | Permite reenviar um evento sem o duplicar (índice único) |
| Validação `$jsonSchema` | Garante os campos de que a aplicação depende, sem perder a flexibilidade em `context` |

**Schema Design Patterns**

- **Embedding:** arrays de interesses e de atividades, documento `context`, respostas das reviews, reviews recentes no POI.
- **Referencing:** `user_id` e `poi_id` usam os ids canónicos do MySQL.
- **Polymorphic:** em `reviews`, avaliações só com estrelas e avaliações com comentário na mesma collection (as primeiras contam para a média, mas não aparecem como comentários, que se filtram com `{text: {$type: "string"}}`); em `user_interactions`, vários tipos de evento com `context` diferente.
- **Subset:** as cinco avaliações com comentário mais recentes ficam copiadas no documento do POI. Uma avaliação nova entra com `$push` + `$position: 0` + `$slice: 5`: se já houver cinco, a mais antiga sai. O validador impõe o mesmo limite (`maxItems: 5`).
- **Computed:** `rating_summary` (média, soma e contagem) e `review_count` atualizados com `$inc` a cada avaliação nova; a média é recalculada no servidor a partir da soma e da contagem.
- **Bounded array:** no máximo 50 respostas por review.
- **Cardinalidade:** embute-se quando o lado "muitos" tem um limite conhecido e referencia-se quando não tem:

| Relação | Cardinalidade | Decisão |
|---|---|---|
| Utilizador → interesses / atividades | um-para-poucos | embutidos em `user_profiles` |
| Review → respostas | um-para-poucos (máx. 50) | embutidas na review |
| POI → avaliações recentes | um-para-poucos (5) | embutidas em `pois` (Subset) |
| POI → todas as avaliações | um-para-muitos, sem limite | collection `reviews`, com `poi_id` |
| Utilizador → eventos | um-para-muitíssimos | collection `user_interactions`, um documento por evento |

- **Considerados e não adotados:** histórico embutido no perfil, todas as avaliações embutidas no POI, média calculada na leitura, Bucket pattern, time series collection, índice TTL e Extended reference. A justificação está em `docs/parte1/nosql_cm.md`, secção 3.2.

### Desempenho

**Índices.**

| Collection | Índice | Consulta |
|---|---|---|
| `user_profiles` | `{user_id: 1}` único | ler o perfil |
| `user_interactions` | `{event_id: 1}` único | idempotência |
| `user_interactions` | `{user_id: 1, timestamp: -1}` | histórico de um utilizador; POIs vistos |
| `user_interactions` | `{event_type: 1, timestamp: -1}` | POIs populares, pesquisas frequentes |
| `reviews` | `{user_id: 1, poi_id: 1}` único | uma avaliação por utilizador e POI; avaliações de um utilizador |
| `reviews` | `{poi_id: 1, created_at: -1}` | comentários de um POI, mais recentes primeiro |
| `pois` | `{poi_id: 1}` único | leitura do documento do POI |
| `pois` | `{location: "2dsphere"}` | pesquisa de locais próximos |

Os índices compostos seguem a regra ESR (Equality, Sort, Range), para que a ordenação seja feita pelo índice. A paginação usa um cursor sobre a data (`before`) em vez de `skip()`, para continuar a usar o índice em páginas avançadas. A collection `pois` não tem índice em `rating_summary.average`: com 585 documentos, a ordenação em memória para os "Imperdíveis" demora 1 ms e o índice só acrescentaria custo a cada avaliação. A análise com medições está no capítulo de índices.

**Impacto da modelação (Subset e Computed).** Para medir o efeito da modelação, e não só dos índices, as duas leituras mais frequentes foram feitas de duas formas: a partir do documento do POI e calculadas a partir da collection `reviews`, como seria sem os padrões Subset e Computed. O script é `benchmarks/mongodb_modelacao.py` (só leituras, mediana de 15 execuções, resultados em `benchmarks/resultados/mongodb_modelacao_2026-12-07.md`).

| Leitura | Variante | Operações | Docs examinados | Tempo servidor | Tempo cliente |
|---|---|---:|---:|---:|---:|
| Página do POI com mais avaliações (56) | documento do POI | 1 | 1 | ≈ 0 ms | 38 ms |
| | calculada a partir de `reviews` | 3 | 117 | ≈ 0 ms | 119 ms |
| "Imperdíveis" (20 melhores, mín. 20 avaliações) | `pois` ordenada pela média | 1 | 585 | 1 ms | 41 ms |
| | `$group` sobre `reviews` | 1 | 20 000 | 20 ms | 61 ms |

- Na página do POI, a modelação passa de 3 consultas para 1. Com os índices de `reviews`, cada consulta é rápida no servidor, por isso o ganho medido (de 119 para 38 ms) vem sobretudo de fazer uma ida ao servidor em vez de três. O trabalho evitado (117 documentos) cresce com o número de avaliações do POI, enquanto o documento do POI tem sempre tamanho limitado (no máximo 5 comentários).
- Nos "Imperdíveis", a agregação tem de ler todas as avaliações (20 000) e o seu custo cresce com elas; ler `pois` custa o mesmo qualquer que seja o número de avaliações. Os dois métodos devolvem os mesmos 20 POIs.
- O preço é pago na escrita: cada avaliação nova faz duas atualizações extra no documento do POI (o `$push`/`$inc` e o recálculo da média). Como uma avaliação é escrita uma vez e lida em todas as visitas à página, a troca compensa.

### Escalabilidade

`user_interactions` é a collection que mais cresce. Em caso de sharding, `user_id` seria a chave natural, porque o histórico de um utilizador ficaria num só shard. `reviews` cresce com as avaliações, mas os documentos de `pois` não: o Subset e o `$slice` mantêm cada um com tamanho limitado, por isso as leituras mais frequentes não ficam mais lentas com o volume. A separação das collections permite tratar cada uma de forma diferente.

### Consistência

Não há transações distribuídas entre MySQL, MongoDB e Qdrant. Favoritos e dados estruturados são fonte de verdade no MySQL; ratings, comentários e coordenadas são fonte de verdade no MongoDB.

Dentro do MongoDB, `reviews` é a fonte de verdade e o documento do POI é uma cópia derivada:

- uma avaliação nova é inserida em `reviews` e depois atualiza o POI de forma incremental (`$push`/`$slice` e `$inc`);
- editar ou apagar uma avaliação reconstrói o resumo e o subset a partir de `reviews`, porque se sair uma das 5 recentes é preciso ir buscar a 6.ª, o que o `$slice` não faz;
- se o documento do POI ainda não tiver a soma dos ratings (documentos criados antes desta versão), é reconstruído a partir de `reviews` na primeira avaliação nova.

Ao apagar utilizadores ou POIs, os serviços limpam os dados MongoDB correspondentes e recalculam os resumos afetados; os eventos antigos de POIs apagados ficam como registo histórico.

### Manutenção

Novos tipos de evento ou novas preferências não exigem migrações. Os validadores `$jsonSchema` impedem a entrada de dados inválidos e são aplicados com `scripts/atualizar_validadores_mongodb.py` sempre que os esquemas mudam (o validador só se aplica às escritas seguintes, por isso não é preciso migrar os documentos existentes). Os índices são criados de forma idempotente quando a aplicação arranca.

## Implementação

- `app/repositories/nosql/mongodb_repository.py`: classe `MongoDBRepository` (PyMongo), com todas as operações.
- `app/repositories/nosql/mongodb_schemas.py`: validadores `$jsonSchema`, tipos de evento e limites (5 reviews recentes, 50 respostas).
- Serviços que usam o MongoDB: `reviews_service.py` (avaliações, preferências, "Imperdíveis"), `historico_service.py` (visitas, pesquisas e histórico, juntando os favoritos do MySQL), `proximidade_service.py` ("Perto daqui"), `localizacao_service.py` (coordenadas para os mapas) e `perfil_service.py` (dados para as recomendações).
- Interface: a página do POI regista a visita e mostra a média, os 5 comentários do documento do POI, "Ver todos os comentários" (lidos de `reviews`), o formulário de avaliação (estrelas obrigatórias, comentário opcional) e "Perto daqui"; a pesquisa regista o evento `search`; o perfil mostra as preferências, o histórico e as avaliações do utilizador.
- `data/generate_mongo_data.py`: gerador de dados sintéticos (2 000 perfis, 300 000 interações e 20 000 avaliações por omissão); também carrega as localizações GeoJSON e calcula os resumos dos POIs.
- `scripts/atualizar_validadores_mongodb.py` e `scripts/check_mongodb_connection.py`: manutenção e teste da ligação.
- `benchmarks/mongodb_indices.py` e `benchmarks/mongodb_modelacao.py`: análise de índices e da modelação.
- `tests/test_mongodb_repository.py`: 21 testes de integração, numa base de teste própria. Cobrem, entre outros, o corte do subset a 5 avaliações, a atualização incremental da média, as avaliações só com estrelas, a validação de esquema e a paginação.

A ligação usa as variáveis `MONGODB_URI` e `MONGODB_DATABASE` do `.env` (ver `.env.example`); as credenciais não vão para o repositório. Se o MongoDB não estiver disponível, a aplicação continua a funcionar sem as secções que dependem dele.

| Método | Operação |
|---|---|
| `get_profile`, `save_profile`, `add_interest`, `remove_interest`, `delete_profile` | gestão do perfil |
| `record_search`, `record_view`, `record_interaction` | registo de eventos |
| `get_recent_interactions(user_id, limit, before, event_type)` | histórico paginado |
| `get_activity_summary` | eventos por tipo (agregação) |
| `get_recently_viewed_poi_ids` | POIs já vistos, para excluir das recomendações |
| `most_viewed_pois`, `top_searches`, `get_recent_searches` | popularidade e pesquisas |
| `create_review`, `update_review`, `delete_review`, `add_reply` | gestão das avaliações (atualizam o documento do POI) |
| `get_reviews_for_poi(poi_id, limit, before, with_text)`, `get_reviews_by_user`, `get_user_review_for_poi` | consulta das avaliações |
| `get_poi_review_summary`, `get_top_rated_pois` | documento do POI e "Imperdíveis" |
| `upsert_poi_location`, `get_poi_coordinates`, `get_poi_ids_with_location`, `find_pois_nearby` | localização e pesquisa geoespacial |
| `refresh_poi_review_summaries` | reconstruir os resumos de vários POIs (carga de dados) |
| `delete_user_data`, `delete_poi_data` | consistência entre bases |
| `ensure_indexes`, `ensure_schema_validation` | configuração |

## Queries principais

```python
# 1. Página do POI: média, contagens e 5 comentários numa só leitura (Subset + Computed)
pois.find_one({"poi_id": 42},
              {"_id": 0, "rating_summary": 1, "review_count": 1, "recent_reviews": 1})

# 2. Avaliação nova: entra no início de recent_reviews e, se já houver 5, sai a mais antiga
pois.update_one({"poi_id": 42}, {
    "$push": {"recent_reviews": {"$each": [resumo], "$position": 0, "$slice": 5}},
    "$inc":  {"review_count": 1, "rating_summary.count": 1, "rating_summary.sum": nota},
})
# ... e a média é recalculada no servidor a partir da soma e da contagem
pois.update_one({"poi_id": 42}, [{"$set": {"rating_summary.average":
    {"$round": [{"$divide": ["$rating_summary.sum", "$rating_summary.count"]}, 2]}}}])

# 3. "Ver todos os comentários": só as avaliações com texto (Polymorphic), paginadas
reviews.find({"poi_id": 42, "text": {"$type": "string"}, "created_at": {"$lt": antes}}) \
       .sort("created_at", -1).limit(10)

# 4. "Imperdíveis": melhor média, lida dos valores pré-calculados
pois.find({"rating_summary.count": {"$gte": 20}}, {"_id": 0, "poi_id": 1, "rating_summary": 1}) \
    .sort([("rating_summary.average", -1), ("rating_summary.count", -1)]).limit(20)

# 5. "Perto daqui": POIs até 2 km, do mais perto para o mais longe (GeoJSON [lon, lat])
pois.find({"location": {"$near": {
    "$geometry": {"type": "Point", "coordinates": [-8.61, 41.15]},
    "$maxDistance": 2000}}})

# 6. Histórico do utilizador (página seguinte: timestamp < último da página anterior)
interactions.find({"user_id": 1}).sort("timestamp", -1).limit(20)

# 7. POIs já vistos (sem repetidos), para não os recomendar
interactions.aggregate([
    {"$match": {"user_id": 1, "event_type": "view"}},
    {"$sort": {"timestamp": -1}},
    {"$group": {"_id": "$context.poi_id", "last_view": {"$first": "$timestamp"}}},
    {"$sort": {"last_view": -1}}, {"$limit": 50},
])

# 8. Preferências (upsert)
profiles.update_one(
    {"user_id": 1},
    {"$set": {"interests": ["museu", "miradouro"], "updated_at": agora},
     "$setOnInsert": {"created_at": agora}},
    upsert=True,
)

# 9. Registar uma pesquisa em linguagem natural
interactions.insert_one({"event_id": str(uuid4()), "user_id": 1, "event_type": "search",
    "context": {"query": "museus no Porto", "result_poi_ids": [11, 3, 27],
                "filters": {"cidade": "Porto"}},
    "timestamp": agora})
```

## Integração com as outras bases de dados

- **Pesquisa em linguagem natural:** o Qdrant devolve os POIs semelhantes ao texto, o MySQL os dados estruturados e o MongoDB regista a pesquisa (texto, primeiros resultados e filtros), que aparece no histórico do perfil.
- **Página de um POI:** o MySQL fornece os dados estruturados; o MongoDB a média, os 5 comentários recentes (numa só leitura do documento do POI), os locais próximos (`$near`) e o registo da visita; o Qdrant os locais semelhantes. Os nomes dos autores dos comentários vêm do MySQL.
- **Recomendações personalizadas:** o MongoDB dá os interesses, os ratings (positivos ≥ 4 e negativos ≤ 2) e os POIs já vistos; o MySQL os favoritos; o Qdrant gera as recomendações. Sem favoritos nem ratings, os interesses permitem o cold start.
- **"Imperdíveis" (página inicial):** o MongoDB dá os POIs com melhor média pré-calculada e o MySQL os seus dados.
- **Perfil e atividade:** o MongoDB dá as preferências, o histórico (visitas, pesquisas e avaliações) e as avaliações do utilizador; o MySQL os dados da conta, os favoritos (que entram no mesmo histórico, ordenados pela data) e os nomes dos POIs.

## Avaliação e limitações

- **Testes:** os 21 testes de integração correm contra o Atlas, numa base própria. Os fluxos da interface (preferências, avaliar com e sem comentário, histórico, pesquisa) foram validados pelos serviços numa base de teste.
- **Escrita em duas collections sem transação:** uma avaliação é inserida em `reviews` e depois atualiza o documento do POI. Se a segunda escrita falhar, o resumo fica desatualizado até à próxima alteração desse POI, mas não se perde informação, porque `reviews` é a fonte de verdade e o resumo pode ser reconstruído (`refresh_poi_review_summaries`). O MongoDB suporta transações multi-documento, mas não foram usadas para manter as escritas simples e rápidas.
- **Editar e apagar são mais caros do que criar:** reconstroem o resumo do POI a partir de `reviews`. São operações raras face à criação e à leitura.
- **Validadores:** alterar o validador de uma collection (`collMod`) exige o papel `dbAdmin` na base.
- **Dados sintéticos:** perfis, eventos e avaliações são gerados; as distribuições foram escolhidas para serem realistas (cauda longa, preferências), mas não substituem dados reais.
- **Medições no Atlas partilhado:** os tempos de cliente incluem a latência de rede, que domina nas consultas pequenas. Por isso as comparações apoiam-se também nos documentos e chaves examinados, que não dependem da rede.

## Justificação da escolha do MongoDB

Foram comparados o MongoDB e o Amazon DynamoDB. O MongoDB foi escolhido por três razões:

- o modelo documental, com validação opcional, adapta-se aos dados semiestruturados (perfis, eventos com `context` variável, avaliações com ou sem comentário) e permite os padrões Subset e Computed com operadores atómicos (`$push`/`$slice`, `$inc`);
- as consultas necessárias (histórico ordenado, agregações de popularidade, filtros sobre qualquer campo, pesquisa por proximidade com `2dsphere`) são feitas no servidor com índices, enquanto no DynamoDB exigiriam desenhar uma tabela por padrão de acesso ou processar os dados na aplicação, e não há índices geoespaciais nativos;
- funciona no Atlas gratuito e localmente, com o PyMongo.
