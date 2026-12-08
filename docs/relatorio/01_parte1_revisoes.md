# Revisões à Parte I após o feedback

*Responsável: todo o grupo*

O enunciado pede que este relatório descreva as revisões feitas à Parte I depois da sessão de feedback (semana 9).
A versão apresentada na sessão está marcada no Git com a tag `parte1-feedback`; a diferença até à versão final pode ser vista com:

```
git diff parte1-feedback..main -- docs/parte1
```

## Feedback recebido

**MongoDB.**

- Os POIs devem ter um documento no MongoDB que permita mostrar logo os 5 comentários mais recentes, sem consultar todos.
- Todos os comentários de um POI devem estar no MongoDB, onde a leitura é mais simples e rápida.
- Quando entra um comentário novo, ele deve ser acrescentado ao documento do POI; se o limite (5) já tiver sido atingido, sai o mais antigo e entra o novo.
- Justificar o modelo com os padrões de desenho: cardinalidade das relações, Subset, Computed e Polymorphic (um POI pode ter avaliações e comentários dos turistas).

**Qdrant.**

- A professora concordou com a abordagem da parte vetorial (modelo de embeddings, coleção `pois` com payload para filtros e o Qdrant como cópia derivada dos POIs) e deixou ao grupo a decisão sobre as questões em aberto da secção 5.
- Por isso mantivemos as opções propostas: payload com os nomes da cidade e da categoria, para filtrar sem converter nomes em ids; sincronização feita pelos serviços (`upsert`/`delete`), com reindexação completa em caso de divergência; avaliação da pesquisa com os 50 casos de teste; e, na análise de índices, a comparação com e sem índice de payload e entre HNSW e pesquisa exata.

**MySQL.**

- A professora distinguiu a avaliação de um utilizador (o rating que ele dá a um POI) dos comentários sobre o POI: quem abre um POI quer ver os comentários de todos os utilizadores de uma só vez. Por isso, os ratings e os comentários passaram para o MongoDB, junto do documento do POI.
- Sobre a localização, a professora aceitou as duas opções (MySQL ou MongoDB, que também tem índices geoespaciais), desde que justificada pelos requisitos. Como a página do POI e o mapa leem a localização junto dos ratings e comentários, passámos as coordenadas para o MongoDB; o MySQL ficou só com os dados estruturados e as relações (utilizadores, destinos, categorias, POIs e favoritos).
- Confirmou que os dados podem ser gerados, desde que o relatório o declare: os utilizadores e os favoritos do MySQL são sintéticos.

## Alterações realizadas

| O que mudou | Porquê | Onde (ficheiro/secção) |
|---|---|---|
| Ratings passaram do MySQL para o MongoDB, junto dos comentários (padrão Subset) | Sugestão da professora: são lidos sempre com o POI e crescem sem limite | `sql/schema.sql` (tabela `rating` removida), secções 1, 2, 3.1, 4.2 e 4.3 |
| Localização (coordenadas) passou do MySQL para o MongoDB | Sugestão da professora: o MongoDB tem índices geoespaciais (2dsphere) e a localização fica junto dos ratings e comentários, no documento do POI; o MySQL fica só com dados estruturados e relações | `sql/schema.sql` (colunas `localizacao` e índices espaciais removidos), secções 1.1, 2, 3.1 e 4.3 |
| Nova collection `pois` no MongoDB com as 5 reviews mais recentes (Subset) e média/contagens pré-calculadas (Computed); todas as reviews na collection `reviews` | Pedido da professora: a página do POI mostra os 5 comentários com uma só leitura. Uma review nova entra com `$push` + `$slice: 5` (sai a mais antiga) e `$inc` nas contagens | `app/repositories/nosql/mongodb_repository.py` (`_add_review_to_poi`), `docs/parte1/nosql_cm.md` secção 3.1 |
| Reviews polimórficas: só estrelas, ou estrelas e comentário (`text` opcional) | Pedido da professora: um POI tem avaliações e comentários dos turistas. As só com estrelas contam na média, mas não entram nos comentários | `mongodb_schemas.py` (`REVIEWS_SCHEMA`), `docs/parte1/nosql_cm.md` secção 3.1 |
| Justificação explícita da cardinalidade (embutir vs. referenciar) | Pedido da professora | `docs/parte1/nosql_cm.md` secção 3.1 (tabela de cardinalidade) |
| Descrição textual do POI ficou no MySQL (`poi.descricao`) | Fonte do texto que gera os embeddings, junto dos restantes dados do POI | `sql/schema.sql`, secções 2 e 3.1 |
| Qdrant passou de Docker local para um servidor do DEI | Um único servidor partilhado pelo grupo, acessível por HTTPS com chave de API | Secção 3.3 e `app/repositories/vector/qdrant_repository.py` (`VECTOR_HTTPS`) |