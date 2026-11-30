# Base de dados NoSQL — MongoDB

*Responsável: Francisca*

## Modelo e decisões

**O que guarda.** Informação semiestruturada dos utilizadores: preferências, histórico de atividade e texto das reviews dos POIs. São dados com campos variáveis, que crescem continuamente (o histórico) e que são lidos quase sempre "por dono" (o utilizador ou o POI), sem junções.

O valor numérico do rating (1 a 5) e os favoritos ficam exclusivamente no MySQL. São relações simples utilizador–POI que beneficiam das chaves estrangeiras, das restrições `UNIQUE`/`CHECK` e do `AVG()`. Assim evita-se duplicar a mesma relação em duas bases.

**Como está organizada.** Três collections:

- `user_profiles`: um documento por utilizador, com as preferências.
- `user_interactions`: um documento por evento (pesquisa, visualização, favorito, rating, review, ...). Só recebe inserções.
- `reviews`: texto das reviews, com as respostas embutidas.

<!-- TODO: exportar o diagrama de docs/parte1/nosql_cm.md (secção 2.1, já com a collection reviews)
     no https://mermaid.live para img/nosql_cm_img.svg e descomentar a linha seguinte. -->
<!-- ![Diagrama de collections do MongoDB](img/nosql_cm_img.svg) -->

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
| `context` | Document | Varia com o tipo: `{query, result_poi_ids}` numa pesquisa, `{poi_id, source}` numa visualização, ... |
| `timestamp` | Date | Momento do evento (UTC) |

**Estrutura de `reviews`:**

| Campo | Tipo | Descrição |
|---|---|---|
| `user_id`, `poi_id` | Long | Autor e POI (par único) |
| `title`, `text` | String | Título opcional e texto (1 a 5000 caracteres) |
| `tags` | Array de Strings | Etiquetas livres |
| `language` | String | Idioma |
| `replies` | Array de `{user_id, text, created_at}` | Respostas embutidas, no máximo 50 |
| `reply_count` | Int | Número de respostas (impõe o limite) |
| `created_at` / `updated_at` | Date | Criação e última edição |

**Relações.** `user_id` e `poi_id` são referências lógicas aos ids do MySQL, não chaves estrangeiras. Um utilizador tem no máximo um perfil, muitos eventos e muitas reviews, e um POI tem muitas reviews. As respostas pertencem à review e ficam embutidas nela.

**Operações principais.**

- Leituras: perfil; histórico paginado e filtrável por tipo; POIs já vistos; pesquisas recentes; reviews de um POI ou de um utilizador; agregações de popularidade (POIs mais vistos, pesquisas mais frequentes).
- Escritas: criar e atualizar perfis (upsert, `$addToSet`/`$pull` nos interesses); registar eventos; criar, editar e apagar reviews (só o autor); responder a reviews.

**Decisões de modelação e justificação**

| Decisão | Justificação |
|---|---|
| Três collections separadas | Ciclos de vida e padrões de acesso diferentes: perfis pequenos e atualizados; histórico enorme e só com inserções; reviews lidas por POI |
| Um documento por evento (e não um array no perfil) | O histórico cresce sem limite; um array no perfil aproximar-se-ia dos 16 MB do BSON e cada evento reescreveria o perfil |
| `context` com conteúdo variável | Polymorphic pattern: campos comuns e indexados no topo, campos específicos do tipo em `context` |
| Respostas embutidas na review, com limite de 50 | São sempre lidas com a review; o limite evita documentos a crescer sem controlo |
| `interests` com os nomes das categorias do MySQL | O mesmo vocabulário do payload do Qdrant, para o cold start das recomendações funcionar sem tradução |
| Texto da review no MongoDB, estrelas no MySQL | O texto é semiestruturado e de tamanho variável; o valor numérico precisa do `AVG` e das restrições do relacional |
| `event_id` UUID gerado pela aplicação | Permite reenviar um evento sem o duplicar (índice único) |
| Validação `$jsonSchema` | Garante os campos de que a aplicação depende, sem perder a flexibilidade em `context` |

**Schema Design Patterns**

- **Embedding:** arrays de interesses e de atividades, documento `context`, respostas das reviews.
- **Referencing:** `user_id` e `poi_id` para os dados do MySQL.
- **Polymorphic:** vários tipos de evento na mesma collection.
- **Bounded array:** limite de 50 respostas por review.
- **Considerados e não adotados:** histórico embutido no perfil, Bucket pattern, time series collection, índice TTL, Extended reference e Computed pattern. A justificação está em `docs/parte1/nosql_cm.md`, secção 3.2.

**Desempenho — índices**

| Collection | Índice | Consulta |
|---|---|---|
| `user_profiles` | `{user_id: 1}` único | ler o perfil |
| `user_interactions` | `{event_id: 1}` único | idempotência |
| `user_interactions` | `{user_id: 1, timestamp: -1}` | histórico de um utilizador; POIs vistos |
| `user_interactions` | `{event_type: 1, timestamp: -1}` | POIs populares, pesquisas frequentes |
| `reviews` | `{user_id: 1, poi_id: 1}` único | uma review por utilizador e POI; reviews de um utilizador |
| `reviews` | `{poi_id: 1, created_at: -1}` | reviews de um POI, mais recentes primeiro |

Os índices compostos seguem a regra ESR (Equality, Sort, Range), para que a ordenação seja feita pelo índice. A paginação usa um cursor sobre a data (`before`) em vez de `skip()`, para continuar a usar o índice em páginas avançadas. A análise com medições está no capítulo de índices.

**Escalabilidade.** `user_interactions` é a collection que mais cresce. Em caso de sharding, `user_id` seria a chave natural, porque o histórico de um utilizador ficaria num só shard. A separação das collections permite tratar cada uma de forma diferente.

**Consistência.** Não há transações distribuídas entre MySQL, MongoDB e Qdrant, e cada informação tem uma única fonte de verdade. Quando um utilizador ou um POI é apagado no MySQL, o serviço chama `delete_user_data` ou `delete_poi_data` no MongoDB. Os eventos antigos de POIs apagados ficam como registo histórico.

**Manutenção.** Novos tipos de evento ou novas preferências não exigem migrações. Os validadores impedem a entrada de dados inválidos.

## Implementação

- `app/repositories/nosql/mongodb_repository.py`: classe `MongoDBRepository` (PyMongo), com todas as operações.
- `app/repositories/nosql/mongodb_schemas.py`: validadores `$jsonSchema` e lista de tipos de evento.
- `data/generate_mongo_data.py`: gerador de dados sintéticos (5 000 perfis, 320 000 eventos e 20 000 reviews por omissão).
- `benchmarks/mongodb_indices.py`: cenário de análise de índices.
- `tests/test_mongodb_repository.py`: 15 testes de integração, numa base de dados de teste própria.

A ligação usa as variáveis `MONGODB_URI` e `MONGODB_DATABASE` (ver `.env.example`).

| Método | Operação |
|---|---|
| `get_profile`, `save_profile`, `add_interest`, `remove_interest`, `delete_profile` | gestão do perfil |
| `record_search`, `record_view`, `record_interaction` | registo de eventos |
| `get_recent_interactions(user_id, limit, before, event_type)` | histórico paginado |
| `get_activity_summary` | eventos por tipo (agregação) |
| `get_recently_viewed_poi_ids` | POIs já vistos, para excluir das recomendações |
| `most_viewed_pois`, `top_searches`, `get_recent_searches` | popularidade e pesquisas |
| `create_review`, `update_review`, `delete_review`, `add_reply` | gestão das reviews |
| `get_reviews_for_poi`, `get_reviews_by_user`, `get_user_review_for_poi`, `count_reviews_for_poi` | consulta das reviews |
| `delete_user_data`, `delete_poi_data` | consistência entre bases |
| `ensure_indexes`, `ensure_schema_validation` | configuração |

## Queries principais

```python
# 1. Perfil
profiles.find_one({"user_id": 1}, {"_id": 0})

# 2. Criar/atualizar perfil
profiles.update_one(
    {"user_id": 1},
    {"$set": {"interests": ["museu", "miradouro"], "budget_level": "medium", ...},
     "$setOnInsert": {"created_at": agora}},
    upsert=True,
)

# 3. Histórico (página seguinte: timestamp < último da página anterior)
interactions.find({"user_id": 1}).sort("timestamp", -1).limit(20)

# 4. POIs já vistos (sem repetidos)
interactions.aggregate([
    {"$match": {"user_id": 1, "event_type": "view"}},
    {"$sort": {"timestamp": -1}},
    {"$group": {"_id": "$context.poi_id", "last_view": {"$first": "$timestamp"}}},
    {"$sort": {"last_view": -1}},
    {"$limit": 50},
])

# 5. POIs mais vistos nos últimos 7 dias
interactions.aggregate([
    {"$match": {"event_type": "view", "timestamp": {"$gte": agora - timedelta(days=7)}}},
    {"$group": {"_id": "$context.poi_id", "views": {"$sum": 1}}},
    {"$sort": {"views": -1}}, {"$limit": 10},
])

# 6. Reviews de um POI
reviews.find({"poi_id": 42}).sort("created_at", -1).limit(10)

# 7. Responder a uma review (só se houver espaço)
reviews.update_one(
    {"_id": review_id, "reply_count": {"$lt": 50}},
    {"$push": {"replies": {"user_id": 7, "text": "...", "created_at": agora}},
     "$inc": {"reply_count": 1}},
)
```

## Integração com as outras bases de dados

- **Pesquisa em linguagem natural:** o Qdrant devolve os POIs semelhantes, o MySQL os detalhes e o rating médio, e o MongoDB regista a pesquisa e sugere as pesquisas recentes.
- **Página de um POI:** o MySQL dá os dados e o rating médio, o Qdrant os semelhantes, o MongoDB as reviews (juntas com as estrelas de cada autor, vindas do MySQL) e o registo da visualização.
- **Recomendações personalizadas:** o MongoDB dá os interesses e os POIs já vistos, o MySQL os favoritos e ratings, e o Qdrant gera as recomendações. No cold start usam-se os interesses e os POIs mais vistos da semana.
- **Perfil e atividade:** o MongoDB dá o perfil, o histórico e as reviews; o MySQL os dados de conta, os favoritos e os nomes dos POIs referidos no histórico.

## Justificação da escolha do MongoDB

Foram comparados o MongoDB e o Amazon DynamoDB. O MongoDB foi escolhido por três razões:

- o modelo documental com validação opcional adapta-se aos dados semiestruturados;
- as consultas necessárias (histórico ordenado, agregações de popularidade, filtros sobre qualquer campo) são feitas no servidor com índices compostos, enquanto no DynamoDB exigiriam desenhar uma tabela por padrão de acesso ou processar os dados na aplicação;
- funciona localmente e no Atlas gratuito, com o PyMongo.
