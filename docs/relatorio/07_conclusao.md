# Conclusão

## Principais decisões

- **Cada dado tem uma única fonte de verdade.** O MySQL guarda os dados estruturados e as relações com integridade garantida (utilizadores, POIs, favoritos). O MongoDB guarda os dados que crescem sem limite ou têm estrutura flexível (interações, avaliações) e a localização, com índice geoespacial. O Qdrant guarda apenas dados derivados (vetores), que podem ser reconstruídos.
- **Os identificadores ligam as bases.** O `poi.id` do MySQL é usado como `poi_id` no MongoDB e como id do ponto no Qdrant, o que evita tabelas de correspondência.
- **O feedback da Parte I melhorou o modelo.** Os ratings, os comentários e a localização passaram do MySQL para o MongoDB. O documento de cada POI guarda as 5 avaliações mais recentes (padrão Subset) e a média pré-calculada (padrão Computed), e a localização usa o índice `2dsphere`.
- **A pesquisa combina regras e vetores.** O vetor capta o significado da frase, mas não respeita bem cidades e categorias. Por isso, estas são detetadas no texto e aplicadas como filtros.

## O que aprendemos

- Não há uma base de dados melhor para tudo: cada consulta da aplicação ficou na base que a resolve de forma mais simples e eficiente.
- Sem transações distribuídas, a consistência entre bases tem de ser garantida pela aplicação (ordem das escritas, recálculo de resumos, reindexação). Ter dados derivados, como os vetores, torna isto mais simples.
- A análise de índices mostrou o mesmo padrão nas três bases: um índice compensa quando o filtro é seletivo e a coleção é grande; em tabelas pequenas ou com filtros pouco seletivos, o ganho é nulo ou negativo, e há sempre custo de espaço e de escrita. Ler o plano de execução (`EXPLAIN`, `explain("executionStats")`, telemetria do Qdrant) foi essencial para perceber os tempos.
- Na pesquisa semântica, a qualidade depende do texto que se transforma em vetor e do modelo escolhido, e tem de ser medida com casos de teste.

## Limitações

- Os utilizadores, favoritos, avaliações e interações são sintéticos. Os POIs foram gerados com apoio de IA e revistos; alguns que não existiam foram substituídos por locais reais.
- Os tempos foram medidos em servidores partilhados (DEI e Atlas), com ruído. Nos cenários com volume, usaram-se dados sintéticos, por isso os resultados servem para comparar planos e ordens de grandeza.
- O login é feito só com o email, sem password, por ser uma prova de conceito.
- A sincronização entre bases é feita pelos serviços, sem fila de eventos, e a indexação do Qdrant lê o ficheiro do dataset e não o MySQL.
- O modelo de embeddings capta o tema geral da frase, mas não negações nem pormenores.

## Trabalho futuro

- Autenticação com password guardada como hash.
- Sincronização por eventos (por exemplo, uma fila de mensagens) entre o MySQL e as outras bases.
- Avaliar a pesquisa com mais casos de teste e métricas como MRR, e experimentar pesquisa híbrida com vetores esparsos.
- Usar dados reais de utilizadores para validar as recomendações.