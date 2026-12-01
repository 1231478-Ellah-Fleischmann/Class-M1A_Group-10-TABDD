# Guia das alterações NoSQL

Este guia explica, sem pressupor conhecimento de MongoDB, o que foi alterado na
implementação NoSQL, como os dados passam pelos ficheiros e como preparar uma
base Atlas exclusiva para executar os testes.

## Resumo: antes e agora

Antes, o MongoDB já guardava perfis de utilizador, eventos de atividade e
reviews, mas as coordenadas dos POIs eram consultadas no ficheiro local e a
avaliação não estava ligada de ponta a ponta à aplicação. Também faltava um
fluxo seguro para atualizar as localizações numa base que já tivesse dados.

Agora a aplicação usa MongoDB para perfis, histórico, reviews e informação
geográfica dos POIs; usa MySQL para os dados relacionais e favoritos; e usa
Qdrant para pesquisa vetorial. Não se substituiu MySQL por MongoDB: cada
tecnologia fica responsável pelo tipo de consulta e de dado para que é mais
adequada.

## As quatro collections MongoDB

Uma *collection* é, aproximadamente, o equivalente a uma tabela: contém
documentos do mesmo domínio.

| Collection | O que guarda | Exemplo de utilização |
|---|---|---|
| `user_profiles` | Preferências atuais de cada utilizador: interesses, estilo de viagem e orçamento. | Recomendar POIs que correspondam aos interesses guardados. |
| `user_interactions` | Eventos acumulados, como pesquisas, visitas a POIs e alterações de perfil. | Mostrar o histórico e detetar POIs vistos recentemente. |
| `reviews` | Reviews completas: utilizador, POI, classificação, texto, respostas e datas. | Consultar todas as reviews de um POI ou as reviews escritas por uma pessoa. |
| `pois` | Localização GeoJSON, resumo das classificações e até cinco reviews recentes de cada POI. | Encontrar POIs próximos e mostrar rapidamente a classificação média. |

As quatro collections não significam que MongoDB seja “melhor” do que MySQL em
tudo. MySQL continua a ser adequado a dados relacionais e favoritos; MongoDB
facilita documentos de preferências e eventos, reviews e pesquisa geográfica.
O Qdrant continua dedicado aos vetores usados na pesquisa semântica.

Separar `reviews` de `pois` evita que o documento de um POI cresça sem limite:
o histórico completo fica em `reviews`, enquanto `pois` guarda apenas um resumo
e uma amostra limitada às cinco reviews mais recentes. Isso permite mostrar a
informação frequente do POI sem ler todas as reviews.

Por exemplo, uma review completa pode ter `poi_id: 42`, `rating: 5` e o texto
escrito pelo utilizador. Em `pois`, o POI 42 pode guardar apenas uma média,
uma contagem, a localização e uma lista curta das reviews recentes. A média e
a lista curta são dados derivados; o histórico completo continua em `reviews`.
Reviews antigas que ainda não tenham `rating` são preservadas: contam para o
número total de reviews, mas não entram na média. O sistema não inventa uma
classificação para completar esses dados.

## O que faz cada um dos 13 ficheiros

| Ficheiro | Antes | O que existe agora e para que serve |
|---|---|---|
| [`README.md`](../../README.md) | As instruções de execução e validação não descreviam claramente a sincronização segura nem a base de testes. | Documenta a preparação e execução, distingue testes de benchmark e alerta para não usar `--reset` numa base com dados úteis. |
| [`mongodb_repository.py`](../../app/repositories/nosql/mongodb_repository.py) | O repositório já tratava perfis, interações e reviews, mas não fornecia o fluxo completo de localização e classificação dos POIs. | Centraliza as operações das quatro collections: índices, validações, GeoJSON, reviews, média/contagem e reviews recentes. É a camada que conversa diretamente com MongoDB. |
| [`mongodb_schemas.py`](../../app/repositories/nosql/mongodb_schemas.py) | Os validadores não cobriam a nova estrutura de POIs e classificações. | Define as regras de formato e tipos para as quatro collections, incluindo classificações de 1 a 5, localização e limite de cinco reviews recentes em `pois`. |
| [`localizacao_service.py`](../../app/services/localizacao_service.py) | As coordenadas eram obtidas do dataset local. | Tenta obter as localizações de MongoDB e mantém o dataset local como alternativa. Converte as coordenadas para o formato esperado pela aplicação quando necessário. |
| [`perfil_service.py`](../../app/services/perfil_service.py) | As recomendações não usavam de forma integrada as preferências, classificações e visitas guardadas no MongoDB. | Liga esses sinais ao perfil e às recomendações, sem transferir para MongoDB os favoritos, que continuam em MySQL. |
| [`reviews_service.py`](../../app/services/reviews_service.py) | Não existia um serviço dedicado a coordenar a lógica de reviews. | Novo serviço entre a interface e o repositório: concentra operações de leitura e escrita de reviews e evita colocar essa lógica toda na interface. |
| [`inicio.py`](../../app/ui/inicio.py) | A interface não completava o fluxo de alterar preferências e criar/consultar reviews. | Apresenta a edição de interesses, o formulário de classificação e comentário, e as reviews no perfil/detalhe do POI; encaminha as operações para os serviços. |
| [`generate_mongo_data.py`](../../data/generate_mongo_data.py) | O gerador criava dados sintéticos, mas não sincronizava as coordenadas e os resumos sem recriar as collections. | Alinha os dados sintéticos com os 2 000 utilizadores do MySQL, inclui classificações e oferece `--sync-pois` para atualizar localizações e resumos sem apagar perfis, eventos ou reviews. |
| [`README.md` da Parte 1](README.md) | A descrição da Parte 1 não refletia todos os papéis e fluxos NoSQL implementados. | Alinha o resumo da arquitetura e as instruções da Parte 1 com a divisão atual entre MySQL e MongoDB. |
| [`nosql_cm.md`](nosql_cm.md) | A descrição técnica NoSQL não incluía integralmente a nova collection geográfica e o fluxo de avaliações. | Explica a estrutura das collections, as validações, os índices e como a aplicação usa os dados NoSQL. |
| [`03_nosql.md`](../relatorio/03_nosql.md) | O capítulo do relatório não refletia a estrutura final e as operações integradas. | Atualiza a explicação da modelação NoSQL, das localizações, das reviews e da ligação à aplicação. |
| [`05_integracao.md`](../relatorio/05_integracao.md) | A integração entre tecnologias e serviços não descrevia o fluxo completo de avaliações e preferências. | Documenta como a interface, os serviços, MySQL, MongoDB e Qdrant cooperam. |
| [`test_mongodb_repository.py`](../../tests/test_mongodb_repository.py) | Os testes exigiam operações destrutivas sobre a base de dados e não tinham o novo fluxo completo. | Testa o repositório e as quatro collections; usa `MONGODB_TEST_DATABASE` (ou `<MONGODB_DATABASE>_test`) e remove documentos de teste sem apagar a base inteira. |

O ficheiro [`.env.example`](../../.env.example) também aparece como modificado
na árvore de trabalho, mas essa alteração já existia antes desta tarefa e não
foi alterada aqui. Não coloques credenciais reais nesse ficheiro nem partilhes
uma URI com palavra-passe em documentação ou no Git.

## De onde vêm as coordenadas

As coordenadas não são criadas pelo Atlas. A fonte local é
[`data/pois.json`](../../data/pois.json), que contém as localizações dos 585
POIs. Em `generate_mongo_data.py`, `LOCATION_FILE` aponta para esse ficheiro.

Ao executar:

```powershell
python -m data.generate_mongo_data --sync-pois
```

o gerador lê latitude e longitude desse JSON e grava cada ponto em MongoDB na
collection `pois`, no formato GeoJSON:

```json
{
  "type": "Point",
  "coordinates": [-8.62, 41.15]
}
```

No GeoJSON a ordem é **longitude, latitude**. O repositório cria um índice
`2dsphere` para permitir consultas geográficas, como procurar POIs próximos.
O comando também recalcula os resumos a partir das reviews existentes. Não
gera novos utilizadores, interações ou reviews sintéticas e não apaga essas
collections; atualiza as localizações e os resumos dos POIs.

Em contraste, `--reset` apaga e recria as collections antes de gerar os dados.
Não o uses na base Atlas que contém dados que queres conservar.

## Para que servem os índices

Um índice é uma estrutura auxiliar para localizar documentos sem percorrer
todos os documentos da collection. É parecido com o índice remissivo de um
livro: acelera certas pesquisas, mas ocupa espaço e tem de ser atualizado
quando os dados mudam.

Neste projeto, por exemplo:

- o índice `2dsphere` permite pesquisas por distância/localização em `pois`;
- índices por utilizador e data ajudam a obter rapidamente as interações
  recentes de uma pessoa;
- índices por POI e data ajudam a listar reviews recentes;
- índices únicos impedem duplicados onde a aplicação espera um só perfil por
  utilizador ou uma única review por par utilizador/POI.

Os índices melhoram consultas específicas; não tornam automaticamente todas
as operações mais rápidas. É por isso que existe também um benchmark de índices.

## O gerador de dados sintéticos

O gerador serve para preparar dados de demonstração e testar operações com um
volume previsível. Não é uma fonte de dados reais dos utilizadores. O modo
normal gera, por omissão, 2 000 perfis, 300 000 interações e 20 000 reviews
sintéticas; o modo `--sync-pois` tem um propósito diferente: sincronizar os
POIs e os resumos sem repovoar esses dados sintéticos.

Antes de apontar o gerador para uma base Atlas, confirma sempre o nome da base
em `MONGODB_DATABASE`. O modo normal recusa-se a substituir collections com
dados, salvo se lhe for passado `--reset`.

## Como preparar e correr os testes de integração

Os testes de `tests.test_mongodb_repository` ligam-se ao servidor definido por
`MONGODB_URI`. Por isso, não são testes puramente locais nem simulados. A
suite usa uma base separada: define `MONGODB_TEST_DATABASE` explicitamente ou,
se não estiver definida, usa `<MONGODB_DATABASE>_test`. No fim, remove os
documentos de teste, mas não apaga a base.

Como a tentativa anterior foi bloqueada por falta de permissão
`createCollection`, configura uma base exclusiva de testes. Não precisas de
criar outro cluster nem de mudar a palavra-passe do utilizador MongoDB.

1. Inicia sessão em [MongoDB Atlas](https://cloud.mongodb.com/) e seleciona a
   organização e o projeto que contêm o cluster indicado por `MONGODB_URI`.
2. No menu do projeto, abre **Security** → **Database Access** (em algumas
   versões, **Database & Network Access** → **Database Access**). Não escolhas
   **Network Access**: essa página controla os IPs autorizados, não as
   permissões de leitura/escrita.
3. Na lista **Database Users**, encontra o utilizador de base de dados que a
   aplicação usa na `MONGODB_URI` e carrega em **Edit**. É o utilizador MongoDB
   da aplicação, não necessariamente a conta/email usada para entrar no Atlas.
4. No teu ecrã, o menu **Built-in Role** só oferece `Read and write to any
   database`, `Only read any database` e `Atlas admin`. Não escolhas
   `Read and write to any database` para tentar limitar o acesso: esse papel
   dá escrita em todas as bases.
5. Usa a secção **Specific Privileges** abaixo. Adiciona estas ações e associa
   cada uma à base `tabdd_nosql_test`, deixando o campo **Collection** vazio
   para abranger as collections dessa base:
   - `find`, `insert`, `update` e `remove` para ler, criar, alterar e limpar
     os documentos dos testes;
   - `createCollection` e `createIndex` para criar as collections e índices;
   - `collMod` para instalar/atualizar os validadores das collections.
6. Carrega em **Update User** ou **Save**. Se esse utilizador já tiver o papel
   `Read and write to any database`, as permissões específicas não o limitam:
   os papéis somam permissões. Para manter o acesso amplo que a aplicação já
   usa, não removas esse papel sem antes planear permissões específicas para a
   base da aplicação. Para uma separação mais segura, usa um utilizador MongoDB
   distinto para os testes, com apenas as ações acima na base de testes.
7. Volta à raiz do projeto e, num terminal PowerShell, define a base de testes
   e corre a suite:

```powershell
$env:MONGODB_TEST_DATABASE = "tabdd_nosql_test"
python -m unittest tests.test_mongodb_repository -v
```

`MONGODB_TEST_DATABASE` escolhe a base usada pela suite; não substitui
`MONGODB_URI` nem muda a base configurada para a aplicação. As permissões
devem ser atribuídas ao utilizador de base de dados no Atlas por alguém com
acesso administrativo ao projeto. A base de testes será criada quando a suite
criar as collections; não é necessário criá-la manualmente.

Se, em vez de uma mensagem de autorização, ocorrer um timeout de ligação, isso
é um problema separado de rede: verifica **Network Access** e permite o IP
atual da tua rede. Não é necessário abrir o acesso a `0.0.0.0/0` para resolver
falta de permissões de base de dados. Não alterei permissões nem regras de rede
no Atlas.

## Testes versus benchmark no README

O comando:

```powershell
python -m unittest tests.test_mongodb_repository -v
```

executa os testes de integração.

Já o comando:

```powershell
python -m benchmarks.mongodb_indices --database smart_tourism_bench
```

não executa testes. Mede e compara consultas com e sem índices, usando a base
de benchmark indicada, e guarda o relatório em `benchmarks/resultados/`.
Mantém essa base separada da base da aplicação e da base de testes.
