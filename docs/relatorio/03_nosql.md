# Base de dados NoSQL — MongoDB

*Responsável: Francisca*

## Modelo e decisões

**O que guarda.** Perfis, histórico de atividade, ratings e reviews dos POIs, além de localização GeoJSON e resumos por POI. O histórico cresce continuamente; os documentos são consultados por utilizador ou por POI.

Os favoritos e os dados estruturados dos POIs ficam no MySQL. Ratings, comentários e coordenadas têm como fonte de verdade o MongoDB, de acordo com o feedback da professora. A descrição do POI continua no MySQL e é também usada para gerar embeddings.

**Como está organizada.** Quatro collections:

- `user_profiles`: um documento por utilizador, com as preferências.
- `user_interactions`: um documento por evento (pesquisa, visualização, favorito, rating, review, ...). Só recebe inserções.
- `reviews`: rating, texto completo e respostas embutidas.
- `pois`: localização GeoJSON, resumo dos ratings e subset das cinco reviews mais recentes.


![Diagrama de collections do MongoDB](img/nosql_cm.png)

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
| `rating` | Inteiro 1–5 | Classificação dada pelo autor |
| `title`, `text` | String | Título e comentário, ambos opcionais (1 a 5000 caracteres); sem `text` é uma avaliação só com estrelas |
| `tags` | Array de Strings | Etiquetas livres |
| `language` | String | Idioma |
| `replies` | Array de `{user_id, text, created_at}` | Respostas embutidas, no máximo 50 |
| `reply_count` | Int | Número de respostas (impõe o limite) |
| `created_at` / `updated_at` | Date | Criação e última edição |

**Estrutura de `pois`:** `poi_id` único; `location` como GeoJSON `Point` (`[longitude, latitude]`); `rating_summary` com média, soma e número de ratings (pré-calculados); `review_count`; `recent_reviews`, no máximo cinco resumos com autor, rating, texto truncado e data.

**Relações.** `user_id` e `poi_id` são referências lógicas aos ids canónicos do MySQL, não chaves estrangeiras. Um utilizador tem no máximo um perfil e uma review por POI. A collection `reviews` guarda o histórico completo; `pois` mantém o subset recente e a localização.

**Operações principais.**

- Leituras: perfil; histórico paginado e filtrável por tipo; POIs já vistos; pesquisas recentes; reviews de um POI ou de um utilizador; agregações de popularidade (POIs mais vistos, pesquisas mais frequentes).
- Escritas: criar e atualizar perfis (upsert); registar eventos; criar, editar e apagar reviews (só o autor), recalculando o resumo do POI; atualizar localização GeoJSON.
- Geoespacial: pesquisa de POIs próximos com índice `2dsphere`.

**Decisões de modelação e justificação**

| Decisão | Justificação |
|---|---|
| Quatro collections separadas | Ciclos de vida diferentes: perfis pequenos; histórico só de inserções; reviews completas; documentos de POI otimizados para geolocalização e leituras rápidas |
| Um documento por evento (e não um array no perfil) | O histórico cresce sem limite; um array no perfil aproximar-se-ia dos 16 MB do BSON e cada evento reescreveria o perfil |
| `context` com conteúdo variável | Polymorphic pattern: campos comuns e indexados no topo, campos específicos do tipo em `context` |
| Respostas embutidas na review, com limite de 50 | São sempre lidas com a review; o limite evita documentos a crescer sem controlo |
| `interests` com os nomes das categorias do MySQL | O mesmo vocabulário do payload do Qdrant, para o cold start das recomendações funcionar sem tradução |
| Ratings e texto juntos em `reviews`, com texto opcional | Polymorphic: só estrelas ou estrelas e comentário na mesma collection; o índice único garante uma avaliação por utilizador/POI e o resumo é pré-calculado em `pois` |
| Subset de cinco reviews em `pois` | A página do POI mostra os 5 comentários mais recentes com uma só leitura; o texto completo de todas as reviews fica em `reviews` |
| Média e contagens pré-calculadas em `pois` | São lidas em cada página e na lista "Imperdíveis"; atualizá-las com `$inc` em cada review é mais barato do que agregar as reviews em cada leitura |
| Coordenadas GeoJSON em `pois` | Ativa consultas geoespaciais com `2dsphere`; longitude vem antes da latitude |
| `event_id` UUID gerado pela aplicação | Permite reenviar um evento sem o duplicar (índice único) |
| Validação `$jsonSchema` | Garante os campos de que a aplicação depende, sem perder a flexibilidade em `context` |

**Schema Design Patterns**

- **Embedding:** arrays de interesses e de atividades, documento `context`, respostas das reviews.
- **Referencing:** `user_id` e `poi_id` usam os ids canónicos do MySQL.
- **Polymorphic:** em `reviews`, avaliações só com estrelas e avaliações com comentário na mesma collection (as primeiras contam para a média, mas não aparecem como comentários); em `user_interactions`, vários tipos de evento com `context` diferente.
- **Bounded array:** limite de 50 respostas por review.
- **Subset:** as cinco reviews mais recentes ficam copiadas no documento do POI. Uma review nova entra com `$push` + `$position: 0` + `$slice: 5`: se já houver cinco, a mais antiga sai. As restantes ficam só em `reviews`.
- **Computed:** `rating_summary` (média, soma, contagem) e `review_count` atualizados com `$inc` a cada review nova; a média é recalculada no servidor a partir da soma e da contagem.
- **Cardinalidade:** embute-se quando o lado "muitos" tem limite (interesses, até 50 respostas, 5 reviews recentes) e referencia-se quando não tem (todas as reviews de um POI, eventos de um utilizador). Tabela completa em `docs/parte1/nosql_cm.md`, secção 3.1.
- **Considerados e não adotados:** histórico embutido no perfil, Bucket pattern, time series collection, índice TTL e Extended reference. A justificação está em `docs/parte1/nosql_cm.md`, secção 3.2.

**Desempenho — índices**

| Collection | Índice | Consulta |
|---|---|---|
| `user_profiles` | `{user_id: 1}` único | ler o perfil |
| `user_interactions` | `{event_id: 1}` único | idempotência |
| `user_interactions` | `{user_id: 1, timestamp: -1}` | histórico de um utilizador; POIs vistos |
| `user_interactions` | `{event_type: 1, timestamp: -1}` | POIs populares, pesquisas frequentes |
| `reviews` | `{user_id: 1, poi_id: 1}` único | uma review por utilizador e POI; reviews de um utilizador |
| `reviews` | `{poi_id: 1, created_at: -1}` | reviews de um POI, mais recentes primeiro |
| `pois` | `{poi_id: 1}` único | leitura/upsert do documento do POI |
| `pois` | `{location: "2dsphere"}` | pesquisa de locais próximos |

Os índices compostos seguem a regra ESR (Equality, Sort, Range), para que a ordenação seja feita pelo índice. A paginação usa um cursor sobre a data (`before`) em vez de `skip()`, para continuar a usar o índice em páginas avançadas. A análise com medições está no capítulo de índices.

**Escalabilidade.** `user_interactions` é a collection que mais cresce. Em caso de sharding, `user_id` seria a chave natural, porque o histórico de um utilizador ficaria num só shard. A separação das collections permite tratar cada uma de forma diferente.

**Consistência.** Não há transações distribuídas entre MySQL, MongoDB e Qdrant. Favoritos e dados estruturados são fonte de verdade no MySQL; ratings, reviews e coordenadas são fonte de verdade no MongoDB. Ao apagar utilizadores/POIs, os serviços limpam as referências Mongo correspondentes; eventos antigos de POIs apagados ficam como registo histórico. Uma review nova atualiza o POI de forma incremental (`$push`/`$slice` e `$inc`); editar ou apagar uma review reconstrói o resumo e o subset a partir de `reviews`, que é a fonte de verdade.

**Manutenção.** Novos tipos de evento ou novas preferências não exigem migrações. Os validadores impedem a entrada de dados inválidos.

## Implementação

- `app/repositories/nosql/mongodb_repository.py`: classe `MongoDBRepository` (PyMongo), com todas as operações.
- `app/repositories/nosql/mongodb_schemas.py`: validadores `$jsonSchema` e lista de tipos de evento.
- `app/services/localizacao_service.py`: leitura de coordenadas MongoDB (com fallback local para o dataset).
- `data/generate_mongo_data.py`: gerador de dados sintéticos (2 000 perfis, 320 000 eventos e 20 000 reviews por omissão); também carrega localizações GeoJSON.
- `benchmarks/mongodb_indices.py`: cenário de análise de índices.
- `tests/test_mongodb_repository.py`: 21 testes de integração, numa base de dados de teste própria (incluem o corte do subset a 5 reviews e a atualização incremental da média).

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
| `upsert_poi_location`, `get_poi_coordinates`, `get_poi_ids_with_location`, `find_pois_nearby` | localização e pesquisa geoespacial |
| `get_poi_review_summary` | média, contagem e subset recente |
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

# 7. POIs próximos (GeoJSON [longitude, latitude], distância em metros)
pois.find({
    "location": {
        "$near": {
            "$geometry": {"type": "Point", "coordinates": [-8.61, 41.15]},
            "$maxDistance": 5000,
        }
    }
})

# 8. Responder a uma review (só se houver espaço)
reviews.update_one(
    {"_id": review_id, "reply_count": {"$lt": 50}},
    {"$push": {"replies": {"user_id": 7, "text": "...", "created_at": agora}},
     "$inc": {"reply_count": 1}},
)
```

## Integração com as outras bases de dados

- **Pesquisa em linguagem natural:** o Qdrant devolve os POIs semelhantes, o MySQL os dados estruturados e o MongoDB regista a pesquisa. O resumo de ratings é consultado na página do POI.
- **Página de um POI:** o MySQL fornece os dados estruturados, o MongoDB as coordenadas, ratings e reviews recentes, e o Qdrant os locais semelhantes.
- **Recomendações personalizadas:** o MongoDB dá interesses, ratings e POIs já vistos; o MySQL fornece favoritos; o Qdrant gera recomendações. Sem ratings/favoritos, os interesses permitem cold start.
- **Perfil e atividade:** o MongoDB dá o perfil, o histórico e as reviews; o MySQL os dados de conta, favoritos e nomes dos POIs referidos no histórico.

Ao alterar uma review, o repositório recalcula o resumo e as cinco reviews recentes embutidas no documento do POI.

## Justificação da escolha do MongoDB

Foram comparados o MongoDB e o Amazon DynamoDB. O MongoDB foi escolhido por três razões:

- o modelo documental com validação opcional adapta-se aos dados semiestruturados, e o índice `2dsphere` suporta pesquisas por proximidade;
- as consultas necessárias (histórico ordenado, agregações de popularidade, filtros sobre qualquer campo) são feitas no servidor com índices compostos, enquanto no DynamoDB exigiriam desenhar uma tabela por padrão de acesso ou processar os dados na aplicação;
- funciona localmente e no Atlas gratuito, com o PyMongo.
