# Arquitetura da aplicação

```mermaid
flowchart TB
    U([Utilizador]) --> UI[Frontend Streamlit]
    UI --> S

    subgraph S[Camada de serviços - Python]
        S1[Pesquisa semântica]
        S2[Página do POI<br/>avaliações e semelhantes]
        S3[Recomendações<br/>personalizadas]
        S4[Perfil, favoritos,<br/>mapa e proximidade]
    end

    E[Modelo de embeddings<br/>multilingual-e5-small]
    S1 --> E
    S3 --> E

    S --> R
    subgraph R[Camada de repositórios]
        R1[Repositório MySQL<br/>mysql-connector]
        R2[Repositório MongoDB<br/>PyMongo]
        R3[Repositório Qdrant<br/>qdrant-client]
    end

    R1 --> M[(MySQL - servidor DEI<br/>utilizadores, POIs, favoritos)]
    R2 --> G[(MongoDB Atlas<br/>perfis, histórico, reviews,<br/>localização 2dsphere)]
    R3 --> Q[(Qdrant - servidor DEI<br/>vetores dos POIs<br/>cópia derivada)]

    I[Script de indexação<br/>data/pois.json] --> E
    I -->|upsert| Q
```
## Fluxo 1: pesquisa em linguagem natural

```mermaid
sequenceDiagram
    actor U as Utilizador
    participant S as Serviço de pesquisa
    participant E as Modelo E5
    participant Q as Qdrant
    participant M as MySQL
    participant G as MongoDB
    U->>S: "museus perto do rio no Porto"
    S->>S: deteta cidade e categoria (filtros)
    S->>E: embed("query: ...")
    E-->>S: vetor 384
    S->>Q: pesquisa top k (filtro cidade/categoria)
    Q-->>S: poi_ids + scores
    S->>M: dados dos POIs WHERE id IN (...)
    M-->>S: nome, morada, preço, descrição
    S->>G: insert evento search (context.query)
    S-->>U: resultados pela ordem do Qdrant
```

## Fluxo 2: página do POI com locais semelhantes

```mermaid
sequenceDiagram
    actor U as Utilizador
    participant S as Serviço do POI
    participant M as MySQL
    participant G as MongoDB
    participant Q as Qdrant
    U->>S: abre o POI 42
    S->>M: dados do POI 42
    M-->>S: nome, morada, preço, descrição (cidade = Porto)
    S->>G: documento do POI 42 (coleção pois)
    G-->>S: coordenadas, resumo dos ratings, reviews recentes
    S->>Q: recomendar a partir do ponto 42, filtro cidade = Porto
    Q-->>S: semelhantes nesta cidade
    S->>Q: recomendar a partir do ponto 42, excluir cidade = Porto
    Q-->>S: semelhantes noutros destinos
    S->>G: POIs a menos de 2 km (índice 2dsphere)
    G-->>S: perto daqui
    S->>M: dados dos POIs semelhantes e próximos
    S->>G: insert evento view (context.poi_id = 42)
    S-->>U: POI + avaliações + semelhantes + perto daqui
```

## Fluxo 3: recomendações personalizadas

```mermaid
sequenceDiagram
    actor U as Utilizador
    participant S as Serviço de recomendações
    participant G as MongoDB
    participant M as MySQL
    participant E as Modelo E5
    participant Q as Qdrant
    U->>S: abre "Para ti"
    S->>G: perfil, reviews do utilizador e eventos view
    G-->>S: interesses, ratings, poi_ids já vistos
    S->>M: favoritos do utilizador
    M-->>S: poi_ids favoritos
    Note over S: positivos = favoritos + rating >= 4<br/>negativos = rating <= 2
    alt tem positivos
        S->>Q: recomendar (positivos, negativos, best_score, excluir vistos)
    else cold start
        S->>E: embed("query: " + interesses)
        S->>Q: pesquisa semântica
    end
    Q-->>S: poi_ids
    S->>M: dados dos POIs
    S-->>U: recomendações
```