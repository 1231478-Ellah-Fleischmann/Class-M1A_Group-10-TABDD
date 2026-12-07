# Impacto da modelação: Subset e Computed (2026-12-07)

Base `smart_tourism`: 585 POIs, 20,000 avaliações. Mediana de 15 execuções (tempo no cliente inclui a rede até ao Atlas).

## M1. Página do POI: média, contagem e 5 comentários mais recentes

| POI | Variante | Operações | Docs examinados | Chaves examinadas | Tempo cliente (ms) |
|---|---|---:|---:|---:|---:|
| 189 (com mais avaliações, 56 avaliações) | documento do POI (Subset + Computed) | 1 | 1 | 1 | 38 |
| | calcular a partir de `reviews` | 3 | 117 | 117 | 119 |
| 280 (mediano, 34 avaliações) | documento do POI (Subset + Computed) | 1 | 1 | 1 | 37 |
| | calcular a partir de `reviews` | 3 | 73 | 73 | 117 |

## M2. "Imperdíveis": 20 POIs com melhor média (mínimo 20 avaliações)

| Variante | Docs examinados | Tempo servidor (ms) | Tempo cliente (ms) |
|---|---:|---:|---:|
| `pois` ordenada por `rating_summary.average` (Computed) | 585 | 1 | 41 |
| agregação `$group` sobre `reviews` | 20,000 | 20 | 61 |

Os dois métodos devolvem 20 dos mesmos 20 POIs (diferenças só por empates e pelo arredondamento da média a 2 casas).
