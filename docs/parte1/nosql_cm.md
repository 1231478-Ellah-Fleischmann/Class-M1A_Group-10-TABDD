# Design da Componente NoSQL — MongoDB

*Smart Tourism Platform · Tópicos Avançados de Bases de Dados*

## 1. Objetivo do MongoDB

No projeto Smart Tourism Platform, a componente NoSQL será implementada utilizando MongoDB, uma base de dados orientada a documentos que permite armazenar informação em estruturas BSON, oferecendo flexibilidade na organização dos dados.

A escolha do MongoDB justifica-se pelas características da informação associada aos utilizadores da plataforma: preferências pessoais, histórico de atividade e texto das reviews. Estes dados são semiestruturados (campos que variam de documento para documento), crescem continuamente (o histórico) e são quase sempre lidos "por dono" (o utilizador ou o POI), sem necessidade de junções.

Assim, o MongoDB será utilizado para armazenar:

- os perfis de preferências dos utilizadores;
- o histórico de interações (pesquisas, visualizações, ...);
- ratings e o texto completo das reviews dos POIs (o comentário é opcional), com as respetivas respostas;
- localização GeoJSON dos POIs, com índice geoespacial;
- um resumo dos ratings e as cinco reviews mais recentes no documento do POI (padrão Subset).

Os **favoritos** permanecem no MySQL, onde beneficiam de chaves estrangeiras e de uma chave composta única. O MySQL também continua a guardar os dados estruturados e a descrição textual do POI. Ratings, comentários e coordenadas têm como fonte de verdade o MongoDB, de acordo com o feedback da professora.

## 2. Organização dos dados

Para organizar a informação, são utilizadas quatro collections:

- `user_profiles`: perfis e preferências dos utilizadores (um documento por utilizador).
- `user_interactions`: histórico de atividade (um documento por evento, só acrescenta).
- `reviews`: ratings e texto completo (opcional) das reviews, com as respostas embutidas.
- `pois`: localização GeoJSON, resumo dos ratings e subconjunto das reviews recentes.

### 2.1. Diagrama de collections

```mermaid
classDiagram
    direction LR

    class user_profiles {
        ObjectId _id PK
        Long user_id UK
        Array~String~ interests
        String travel_style
        String budget_level
        Array~String~ preferred_activities
        Date created_at
        Date updated_at
    }

    class user_interactions {
        ObjectId _id PK
        String event_id UK
        Long user_id
        String event_type
        Object context
        Date timestamp
    }

    class reviews {
        ObjectId _id PK
        Long user_id
        Long poi_id
        Int rating
        String title
        String text
        Array~String~ tags
        String language
        Array~Reply~ replies
        Int reply_count
        Date created_at
        Date updated_at
    }

    class pois {
        Long poi_id UK
        GeoJSON location
        Object rating_summary
        Int review_count
        Array~ReviewSummary~ recent_reviews
    }

    class Reply {
        Long user_id
        String text
        Date created_at
    }

    user_profiles --> user_interactions : user_id
    user_profiles --> reviews : user_id
    reviews *-- Reply : embutido (máx. 50)
    pois "1" <-- "*" reviews : poi_id lógico

    note for user_interactions "context varia com event_type:\nsearch → query, result_poi_ids\nview → poi_id, source"
    note for reviews "UNIQUE (user_id, poi_id)\nrating 1–5; text opcional (só estrelas)"
    note for pois "location: GeoJSON Point\nrating_summary {average, count, sum} (Computed)
5 reviews recentes com texto (Subset)"
```

`user_id` e `poi_id` são referências lógicas aos identificadores `BIGINT` de `utilizador.id` e `poi.id` no MySQL. A collection `pois` mantém no MongoDB a localização e os dados derivados de ratings/reviews; os restantes dados estruturados do POI continuam no MySQL. O MongoDB não impõe chaves estrangeiras nem integridade referencial entre collections ou entre bases de dados; essa responsabilidade é da aplicação (secção 6.4).

### 2.2. Perfis dos utilizadores — `user_profiles`

Esta collection guarda as preferências de cada utilizador, permitindo personalizar a sua experiência na plataforma.

| Campo | Tipo de dados | Descrição |
|---|---|---|
| `_id` | ObjectId | Identificador automático do documento |
| `user_id` | Inteiro de 64 bits | Referência lógica a `utilizador.id` no MySQL (único) |
| `interests` | Array de Strings | Categorias de interesse — **nomes de `categoria.nome` do MySQL** |
| `travel_style` | String | Estilo de viagem preferido |
| `budget_level` | String | Nível de orçamento: `low`, `medium` ou `high` |
| `preferred_activities` | Array de Strings | Atividades preferidas |
| `created_at` / `updated_at` | Date | Datas de criação e de última alteração |

Exemplo de documento:

```javascript
{
    "user_id": 1,
    "interests": ["museu", "miradouro"],
    "travel_style": "relaxed",
    "budget_level": "medium",
    "preferred_activities": ["walking", "photography"],
    "created_at": ISODate("2026-10-19T10:00:00Z"),
    "updated_at": ISODate("2026-11-02T18:30:00Z")
}
```

Os `interests` usam o **mesmo vocabulário das categorias do MySQL** (`museu`, `praia`, `miradouro`, ...), que é também o valor guardado no payload do Qdrant. Assim, um utilizador novo sem histórico (cold start) pode receber recomendações filtradas ou construídas a partir dessas categorias, sem tradução entre vocabulários.

A utilização de arrays permite guardar vários interesses e atividades diretamente no documento do utilizador, evitando collections adicionais, e permite alterações atómicas com `$addToSet` / `$pull`.

### 2.3. Histórico de atividade — `user_interactions`

Esta collection regista as interações dos utilizadores com a plataforma.

| Campo | Tipo de dados | Descrição |
|---|---|---|
| `_id` | ObjectId | Identificador automático do documento |
| `event_id` | String (UUID) | Identificador único do evento, gerado pela aplicação |
| `user_id` | Inteiro de 64 bits | Referência lógica a `utilizador.id` no MySQL |
| `event_type` | String | Tipo de interação (lista fechada, ver abaixo) |
| `context` | Document / Object | Informação adicional, variável com o tipo |
| `timestamp` | Date | Data e hora da interação (UTC) |

| `event_type` | Conteúdo de `context` |
|---|---|
| `search` | `query`, `result_poi_ids` (top 10), `filters` |
| `view` | `poi_id`, `source` (search, recommendation, similar, map) |
| `favorite_add` / `favorite_remove` | `poi_id` |
| `rating` | `poi_id`, `value` |
| `review` | `poi_id`, `review_id` |
| `profile_update` | — |

Exemplo:

```javascript
{
    "event_id": "6f1c0c1e-2b8f-4a55-9a8e-6a1f3e0b7d21",
    "user_id": 1,
    "event_type": "search",
    "context": {
        "query": "museus para visitar no Porto",
        "result_poi_ids": [11, 3, 27]
    },
    "timestamp": ISODate("2026-10-19T11:00:00Z")
}
```

O histórico é organizado em documentos independentes (um por evento), o que permite acrescentar eventos sem modificar registos anteriores e evita que o documento do utilizador cresça sem limite.

Os eventos `favorite_*` são apenas o registo temporal da ação; a fonte de verdade dos favoritos é o MySQL. Ratings têm como fonte de verdade a collection `reviews` e o evento `rating` regista a atividade para o histórico.

### 2.4. Reviews — `reviews`

Esta collection guarda o texto das reviews que os utilizadores escrevem sobre os POIs.

| Campo | Tipo de dados | Descrição |
|---|---|---|
| `_id` | ObjectId | Identificador da review |
| `user_id` | Inteiro de 64 bits | Autor (referência lógica a `utilizador.id`) |
| `poi_id` | Inteiro de 64 bits | POI avaliado (referência lógica a `poi.id`) |
| `rating` | Inteiro entre 1 e 5 | Classificação numérica do autor |
| `title` | String / null | Título opcional |
| `text` | String (opcional) | Comentário (1 a 5000 caracteres). Não existe nas avaliações só com estrelas |
| `tags` | Array de Strings | Etiquetas livres (`vista`, `família`, ...) |
| `language` | String | Idioma do texto |
| `replies` | Array de documentos | Respostas embutidas: `{user_id, text, created_at}` (máximo 50) |
| `reply_count` | Inteiro | Número de respostas (usado para impor o limite) |
| `created_at` / `updated_at` | Date | Datas de criação e de última edição |

Exemplo:

```javascript
{
    "user_id": 7,
    "poi_id": 42,
    "rating": 5,
    "title": "Vista incrível",
    "text": "A vista é fantástica ao fim da tarde. Recomendo ir cedo para evitar filas.",
    "tags": ["vista", "cheio"],
    "language": "pt",
    "replies": [
        { "user_id": 12, "text": "Obrigado pela dica!", "created_at": ISODate("2026-10-21T09:00:00Z") }
    ],
    "reply_count": 1,
    "created_at": ISODate("2026-10-20T17:45:00Z"),
    "updated_at": ISODate("2026-10-20T17:45:00Z")
}
```

Cada utilizador escreve no máximo uma review por POI (índice único `(user_id, poi_id)`). O texto completo e o rating ficam juntos em `reviews`; `pois` mantém uma média, uma contagem e até cinco reviews recentes para leitura rápida na página do POI.

### 2.5. Relações entre os dados

- Um utilizador do MySQL tem no máximo um perfil em `user_profiles` (1:0..1).
- Um utilizador gera vários eventos em `user_interactions` (1:N).
- Um utilizador escreve várias reviews e um POI recebe várias reviews (N:M resolvida pela própria collection `reviews`, com par único).
- Uma review tem várias respostas, embutidas no próprio documento (1:N limitada).

## 3. Schema Design Patterns

### 3.1. Padrões utilizados

**Embedding.** Informação que é sempre lida em conjunto com o documento principal fica dentro dele:

- arrays `interests` e `preferred_activities` em `user_profiles`;
- documento `context` em `user_interactions`;
- array `replies` em `reviews` — as respostas só são mostradas junto da review.

**Referencing e GeoJSON.** `user_id` e `poi_id` mantêm referências lógicas aos ids canónicos do MySQL. Os dados estruturados do POI continuam no MySQL, mas as coordenadas são guardadas na collection `pois` como GeoJSON, conforme a decisão após o feedback.

**Polymorphic pattern.** É usado em duas collections:

- `reviews`: um turista pode dar só estrelas ou dar estrelas e escrever um comentário. As duas formas ficam na mesma collection: todas têm `user_id`, `poi_id`, `rating` e datas, e só as que têm comentário têm o campo `text`. As avaliações só com estrelas contam para a média do POI (`rating_summary`), mas não entram nos comentários (`recent_reviews`, `review_count`, "Ver todos"), que filtram por `{text: {$type: "string"}}`. Assim não é preciso uma collection para ratings e outra para comentários, e a regra "uma avaliação por utilizador e POI" é garantida por um só índice único.
- `user_interactions`: todos os eventos partilham os campos de topo (`user_id`, `event_type`, `timestamp`), que são os indexados, e diferem apenas no `context`. Uma só collection guarda tipos de evento diferentes sem precisar de uma tabela por tipo.

**Bounded array (limite ao embedding).** As respostas a uma review são embutidas, mas limitadas a 50 (`reply_count` no filtro do `update` e `maxItems` no validador). Sem limite, um documento muito popular poderia crescer até aos 16 MB do BSON.

**Subset pattern.** A página de um POI mostra os 5 comentários mais recentes, e só quem carrega em "Ver todos" precisa dos restantes. Por isso o histórico completo fica na collection `reviews` e o documento do POI em `pois` guarda uma cópia resumida das 5 reviews mais recentes (`recent_reviews`). A página do POI faz uma só leitura, por `poi_id`, sem consultar `reviews`.

Quando entra uma review nova, o array é atualizado com um único `update`:

```python
pois.update_one({"poi_id": 42}, {
    "$push": {"recent_reviews": {"$each": [nova], "$position": 0, "$slice": 5}},
    "$inc":  {"review_count": 1, "rating_summary.count": 1, "rating_summary.sum": nota},
})
```

O `$position: 0` põe a review nova no início e o `$slice: 5` corta o array: se já houver 5, a mais antiga sai. O array nunca passa do limite, que também é imposto pelo validador (`maxItems: 5`). Quando uma review é editada ou apagada, o resumo é reconstruído a partir de `reviews` (se a apagada estava entre as 5, é preciso ir buscar a 6.ª, o que o `$slice` não faz). São operações raras face à criação.

**Computed pattern.** A média e o número de avaliações de cada POI são lidos muitas vezes (página do POI, "Imperdíveis") e mudam pouco. Em vez de os calcular com `$avg` sobre `reviews` a cada leitura, ficam pré-calculados no documento do POI (`rating_summary.average`, `count`, `sum` e `review_count`). A soma e a contagem são atualizadas com `$inc` (atómico, sem reler nada) e a média é recalculada a partir delas no próprio servidor:

```python
pois.update_one({"poi_id": 42}, [{"$set": {"rating_summary.average":
    {"$round": [{"$divide": ["$rating_summary.sum", "$rating_summary.count"]}, 2]}}}])
```

Guardar a soma, e não só a média, é o que permite atualizar a média sem perder precisão. A consulta "Imperdíveis" (`get_top_rated_pois`) ordena os 585 POIs por `rating_summary.average`, sem agregar as 20 000 reviews.

**Cardinalidade (embutir ou referenciar).** A escolha entre embutir e referenciar seguiu o número de elementos de cada relação:

| Relação | Cardinalidade | Decisão |
|---|---|---|
| Utilizador → interesses / atividades | um-para-poucos (até ~10) | embutidos em `user_profiles` |
| Review → respostas | um-para-poucos, limitado a 50 | embutidas na review |
| POI → reviews recentes | um-para-poucos, fixo em 5 | embutidas em `pois` (Subset) |
| POI → todas as reviews | um-para-muitos, sem limite | collection `reviews`, referência `poi_id` |
| Utilizador → eventos | um-para-muitíssimos (milhares) | collection `user_interactions`, um documento por evento |
| Utilizador / POI → dados no MySQL | entre bases | referência lógica `user_id` / `poi_id` |

Embutir só quando o lado "muitos" tem um limite conhecido evita documentos a crescer até aos 16 MB do BSON. Quando não há limite, o lado "muitos" fica numa collection própria com índice no campo de referência.

**Separação de collections por ciclo de vida.** Os perfis são poucos e atualizados; o histórico é muito grande e só recebe inserções; as reviews são consultadas por POI/utilizador; a collection `pois` serve a localização e a apresentação rápida do resumo. Cada collection tem os índices adequados ao seu padrão de acesso.

### 3.2. Padrões considerados e não adotados

| Padrão | Ideia | Porque não foi adotado |
|---|---|---|
| Histórico embutido no perfil | Array `history` dentro de `user_profiles` | Crescimento sem limite (limite de 16 MB), e cada evento reescreveria o documento do perfil |
| Bucket pattern | Um documento por utilizador e por dia com um array de eventos | Reduz o número de documentos e o tamanho dos índices, mas complica a paginação e a agregação; com o volume previsto não compensa |
| Time series collection | Collection otimizada para séries temporais | Não suporta índices únicos (`event_id`) e as atualizações/remoções são limitadas; o volume do projeto não o exige |
| Índice TTL em `timestamp` | Apagar automaticamente eventos com mais de N meses | O histórico completo é usado nas recomendações; fica como opção se o volume crescer |
| Extended reference (copiar nome do POI para o evento/review) | Evitar ir ao MySQL para mostrar o nome | Duplicação que fica desatualizada se o nome mudar; a aplicação já vai ao MySQL buscar os dados do POI |
| Todas as reviews embutidas no POI | Uma só leitura para a página inteira | Um-para-muitos sem limite: um POI popular ultrapassaria os 16 MB e cada review nova reescreveria um documento cada vez maior. Por isso só as 5 recentes ficam embutidas (Subset) |
| Média calculada na leitura (`$avg` sobre `reviews`) | Nenhuma duplicação | A média é lida em cada página e na lista "Imperdíveis"; agregar milhares de reviews a cada leitura custa mais do que manter o valor pré-calculado (Computed) |

### 3.3. Validação de esquema

Apesar da flexibilidade do modelo documental, os campos de que a aplicação depende são garantidos por validadores `$jsonSchema` (`app/repositories/nosql/mongodb_schemas.py`):

- campos obrigatórios e tipos (`user_id` inteiro positivo, `timestamp` do tipo `date`, ...);
- `event_type` restrito à lista fechada de tipos;
- `budget_level` restrito a `low`/`medium`/`high`;
- `text` da review entre 1 e 5000 caracteres e no máximo 50 respostas.

O conteúdo de `context` continua livre: a flexibilidade fica onde é precisa e as regras onde a aplicação depende delas.

## 4. Operações

A comunicação entre a aplicação Python e o MongoDB é feita através da biblioteca PyMongo, na classe `MongoDBRepository` (`app/repositories/nosql/mongodb_repository.py`). A ligação usa as variáveis `MONGODB_URI` e `MONGODB_DATABASE` (ver `.env.example`).

| Funcionalidade | Operação | Método |
|---|---|---|
| Perfil | ler / criar ou atualizar (upsert) / apagar | `get_profile`, `save_profile`, `delete_profile` |
| Perfil | acrescentar / remover um interesse | `add_interest` (`$addToSet`), `remove_interest` (`$pull`) |
| Histórico | registar pesquisa, visualização ou outro evento | `record_search`, `record_view`, `record_interaction` |
| Histórico | ver atividade, paginada e filtrável por tipo | `get_recent_interactions(user_id, limit, before, event_type)` |
| Histórico | resumo por tipo de evento | `get_activity_summary` (agregação) |
| Recomendações | POIs já vistos (para não recomendar) | `get_recently_viewed_poi_ids` (agregação) |
| Recomendações | POIs mais vistos nos últimos N dias | `most_viewed_pois` (agregação) |
| Pesquisa | pesquisas recentes / mais frequentes | `get_recent_searches`, `top_searches` |
| Reviews | criar / editar / apagar (só o autor) | `create_review`, `update_review`, `delete_review` |
| Reviews | listar por POI (paginado) ou por utilizador | `get_reviews_for_poi`, `get_reviews_by_user` |
| Reviews | responder | `add_reply` |
| POIs | guardar coordenadas GeoJSON / consultar coordenadas | `upsert_poi_location`, `get_poi_coordinates`, `get_poi_ids_with_location` |
| POIs | pesquisa por proximidade / ler resumo das reviews | `find_pois_nearby`, `get_poi_review_summary` |
| Consistência | apagar dados de um utilizador / de um POI | `delete_user_data`, `delete_poi_data` |

Exemplos das consultas principais:

```python
# perfil de um utilizador
profiles.find_one({"user_id": 1}, {"_id": 0})

# 20 interações mais recentes; página seguinte com before = timestamp do último elemento
interactions.find({"user_id": 1, "timestamp": {"$lt": before}}).sort("timestamp", -1).limit(20)

# POIs mais vistos nos últimos 7 dias
interactions.aggregate([
    {"$match": {"event_type": "view", "timestamp": {"$gte": agora - timedelta(days=7)}}},
    {"$group": {"_id": "$context.poi_id", "views": {"$sum": 1}}},
    {"$sort": {"views": -1}},
    {"$limit": 10},
])

# reviews de um POI, mais recentes primeiro
reviews.find({"poi_id": 42}).sort("created_at", -1).limit(10)

# resposta a uma review, só se ainda houver espaço
reviews.update_one(
    {"_id": review_id, "reply_count": {"$lt": 50}},
    {"$push": {"replies": {...}}, "$inc": {"reply_count": 1}},
)

# POIs até 5 km, ordenados por proximidade (índice 2dsphere)
pois.find({
    "location": {
        "$near": {
            "$geometry": {"type": "Point", "coordinates": [-8.61, 41.15]},
            "$maxDistance": 5000,
        }
    }
})
```

A paginação é feita por cursor (`before`) e não com `skip()`: o `skip(n)` obriga o servidor a percorrer e descartar `n` entradas, enquanto o filtro `timestamp < before` continua a usar o índice diretamente.

## 5. Índices

Os índices foram definidos a partir das consultas da secção 4, não à priori.

| Collection | Índice | Consulta que serve |
|---|---|---|
| `user_profiles` | `{user_id: 1}` único | ler o perfil; garante um perfil por utilizador |
| `user_interactions` | `{event_id: 1}` único | evita eventos duplicados (idempotência de reenvios) |
| `user_interactions` | `{user_id: 1, timestamp: -1}` | histórico de um utilizador, já ordenado; POIs vistos |
| `user_interactions` | `{event_type: 1, timestamp: -1}` | eventos de um tipo num intervalo (POIs populares, pesquisas frequentes) |
| `reviews` | `{user_id: 1, poi_id: 1}` único | uma review por utilizador e POI; reviews de um utilizador |
| `reviews` | `{poi_id: 1, created_at: -1}` | reviews de um POI, mais recentes primeiro |
| `pois` | `{poi_id: 1}` único | localizar o documento de POI |
| `pois` | `{location: "2dsphere"}` | pesquisa geoespacial por proximidade |

Nos índices compostos foi seguida a regra **ESR (Equality, Sort, Range)**: primeiro o campo filtrado por igualdade (`user_id`, `event_type`, `poi_id`), depois o campo de ordenação/intervalo (`timestamp`, `created_at`). Assim o MongoDB lê as entradas já pela ordem pedida e pára ao fim de `limit` entradas, sem etapa `SORT` em memória.

O índice único `(user_id, poi_id)` das reviews serve também a consulta "reviews de um utilizador" (prefixo `user_id`); como um utilizador tem poucas reviews, a ordenação em memória é desprezável e não se justifica um terceiro índice.

Os índices ocupam espaço e tornam as escritas mais caras (cada inserção em `user_interactions` atualiza 4 árvores B). Por isso não foram criados índices para consultas raras, como a remoção das interações de um POI apagado.

A análise do impacto dos índices, com medições, está em `docs/relatorio/06_indices.md` e no script `benchmarks/mongodb_indices.py`.

## 6. Integração com as outras bases de dados

O MongoDB é integrado com o MySQL e o Qdrant através da camada de serviços Python, que coordena as operações entre os sistemas.

### 6.1. Pesquisa em linguagem natural

O Qdrant devolve os `poi_id` semanticamente mais próximos da pesquisa; o MySQL fornece os dados estruturados; o MongoDB regista o evento `search` com a query e os primeiros resultados. O resumo do rating é lido na página de detalhe do POI.

### 6.2. Página de um POI

O MySQL fornece os dados estruturados do POI; o MongoDB fornece as coordenadas, o resumo do rating e as reviews recentes; a collection `reviews` mantém o texto completo e o rating de cada autor. O Qdrant devolve locais semelhantes e o MongoDB regista o evento `view`.

### 6.3. Recomendações personalizadas

O MongoDB fornece os interesses do perfil, ratings e POIs já vistos; o MySQL fornece os favoritos; o Qdrant gera as recomendações. Ratings ≥ 4 são positivos, ratings ≤ 2 são negativos. Sem favoritos ou ratings, os interesses do perfil permitem recomendações de cold start.

### 6.4. Consistência entre bases

Não existem transações distribuídas entre MySQL, MongoDB e Qdrant. Cada informação tem uma única fonte de verdade e a aplicação mantém as referências coerentes:

- ao apagar um utilizador no MySQL, o serviço chama `delete_user_data(user_id)`;
- ao apagar um utilizador, o serviço chama `delete_user_data(user_id)` e recalcula os resumos dos POIs afetados;
- ao apagar um POI, o serviço chama `delete_poi_data(poi_id)` e remove o vetor do Qdrant; os eventos antigos ficam como registo histórico;
- ao criar, editar ou apagar uma review, a operação altera `reviews` e recalcula o resumo e o subconjunto recente em `pois`, dentro do MongoDB.

## 7. Justificação da escolha do MongoDB

Para a componente NoSQL foram consideradas duas alternativas: MongoDB e Amazon DynamoDB.

| Critério | MongoDB | Amazon DynamoDB |
|---|---|---|
| Modelo de dados | Base de dados orientada a documentos BSON | Base de dados NoSQL de chave-valor e documentos |
| Flexibilidade | Documentos com campos e estruturas variáveis, com validação opcional (`$jsonSchema`) | Atributos flexíveis, mas o desenho depende das chaves de partição |
| Consultas | Filtros sobre qualquer campo, ordenação e pipeline de agregação | Otimizado para acessos por chave; agregações têm de ser feitas na aplicação |
| Indexação | Índices simples, compostos, únicos, multikey, parciais, TTL | Índices secundários locais e globais, em número limitado |
| Escalabilidade | Replicação e sharding | Escalabilidade gerida pela AWS |
| Implementação | PyMongo; Atlas com tier gratuito; corre também localmente | SDK da AWS; dependente da cloud da AWS |

A escolha do MongoDB foi motivada pela adequação do modelo documental aos dados semiestruturados dos utilizadores e pelas consultas que a aplicação precisa: as agregações de popularidade e o histórico ordenado são feitos no servidor, com índices compostos, o que no DynamoDB obrigaria a desenhar uma tabela por padrão de acesso ou a processar os dados na aplicação.

### 7.1. Impacto na performance, escalabilidade e manutenção

**Performance:** os índices compostos (ESR) servem as consultas frequentes lendo apenas as entradas necessárias; o embedding evita leituras adicionais (respostas junto da review, contexto junto do evento).

**Escalabilidade:** `user_interactions` é a collection que mais cresce. Em caso de sharding, `user_id` seria a chave natural (as consultas do histórico ficariam num só shard). A separação das collections permite tratar cada uma de forma diferente.

**Manutenção:** a estrutura flexível permite acrescentar novos tipos de evento ou novos campos às preferências sem migrações; os validadores impedem que dados inválidos entrem por engano.

## 8. Conclusão

O MongoDB guarda perfis, histórico, ratings e reviews semiestruturadas, bem como localizações GeoJSON e resumos de POIs. Os padrões Embedding, Referencing, Polymorphic, Subset e Computed, escolhidos a partir da cardinalidade de cada relação, com limites ao crescimento dos documentos e validação de esquema, equilibram flexibilidade e eficiência. Através do backend Python, estes dados alimentam a pesquisa, a página do POI, a pesquisa geoespacial e as recomendações, em conjunto com o MySQL e o Qdrant.
