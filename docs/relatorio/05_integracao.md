# Arquitetura e integração entre bases de dados

*Responsável: todo o grupo*

## Arquitetura da aplicação

O frontend Streamlit chama serviços Python; estes coordenam as consultas e escritas, sem ligação direta entre as bases.
![Arquitetura da aplicação](img/arquitetura.png)

| Sistema | Fonte de verdade / papel |
|---|---|
| MySQL | Utilizadores e contas, destinos, categorias, dados estruturados dos POIs e favoritos |
| MongoDB Atlas | Preferências e histórico; ratings e reviews; coordenadas GeoJSON; resumo e subset das reviews recentes por POI |
| Qdrant | Embeddings e payload de pesquisa; dados derivados que podem ser reconstruídos |

O identificador `poi.id` (MySQL) é reutilizado como `poi_id` no MongoDB e como id do ponto no Qdrant. `user_id` liga o perfil/interações/reviews do MongoDB à conta MySQL.

## Funcionalidades que integram várias bases

1. **Pesquisa semântica:** o texto é convertido num embedding; Qdrant devolve ids de POIs, MySQL devolve os detalhes estruturados e MongoDB regista a pesquisa do utilizador. O resumo das avaliações é consultado na página de detalhe.
![Fluxo da pesquisa semântica](img/fluxo_pesquisa.png)
2. **Página de POI:** MySQL fornece nome, destino, categoria e descrição; MongoDB fornece localização, média/contagem de ratings e as reviews recentes. A collection `reviews` mantém cada rating e o comentário completo. Qdrant fornece locais semanticamente semelhantes.
![Fluxo da página do POI](img/fluxo_poi.png)
3. **Recomendações:** favoritos vêm do MySQL; interesses, avaliações e visitas anteriores vêm do MongoDB; Qdrant recomenda POIs com base em exemplos positivos/negativos e exclui locais já vistos. Se não houver favoritos ou ratings, os interesses servem para o cold start.
![Fluxo das recomendações](img/fluxo_recomendacoes.png)
4. **Mapa e proximidade:** o mapa obtém coordenadas GeoJSON de MongoDB e detalhes de apresentação do MySQL; o repositório também disponibiliza pesquisa por proximidade com o índice `2dsphere`. O dataset local só é usado como fallback quando MongoDB não está disponível.
5. **Perfil:** MySQL fornece a conta/favoritos; MongoDB fornece interesses editáveis, histórico e avaliações escritas pelo utilizador.

O padrão Subset guarda a média/contagem e no máximo cinco reviews recentes no documento MongoDB do POI. O histórico integral continua em `reviews`; assim, a página pode apresentar o resumo sem carregar todos os comentários.

## Consistência entre bases

Não existem transações distribuídas entre MySQL, MongoDB e Qdrant. Cada conjunto de dados tem uma fonte de verdade, e os serviços coordenam atualizações:

- Favoritos e dados estruturados são mantidos no MySQL; ratings, texto das reviews e coordenadas são mantidos no MongoDB.
- Criar uma review insere-a em `reviews` e atualiza o documento do POI de forma incremental (`$push` com `$slice: 5` em `recent_reviews` e `$inc` em `rating_summary` e `review_count`); editar ou apagar reconstrói esses campos a partir de `reviews`. Como são documentos MongoDB distintos, uma falha entre as escritas pode deixar o resumo temporariamente desatualizado; o histórico completo em `reviews` é a fonte de verdade.
- Apagar um utilizador remove perfil, interações e reviews MongoDB; os resumos dos POIs afetados são recalculados.
- Apagar um POI remove o documento MongoDB e as reviews associadas e também o vetor Qdrant. Os eventos históricos permanecem para auditoria, mas os POIs removidos deixam de aparecer na aplicação.
- Se Qdrant perder/ficar com dados antigos, os vetores são derivados e podem ser reconstruídos a partir dos POIs do MySQL.
