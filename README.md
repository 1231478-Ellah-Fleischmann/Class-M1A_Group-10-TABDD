# Class-M1A_Group-10-TABDD

Projeto de Persistência Poliglota — **Smart Tourism Platform**
Unidade curricular: Tópicos Avançados de Bases de Dados (DEI, ISEP)

Plataforma de turismo em Python que integra três paradigmas de persistência: relacional, NoSQL e vetorial.

## Tecnologias

| Camada | Tecnologia | Estado |
|---|---|---|
| Relacional | MySQL (servidor do DEI) | Decidido |
| NoSQL | MongoDB (Atlas) | Decidido |
| Vetorial | Qdrant (Docker, servidor do DEI) | Decidido |
| Embeddings | `intfloat/multilingual-e5-small` (384 dimensões) | Decidido |
| Aplicação | Python | Decidido |
| Frontend | Streamlit (mapas com folium e pydeck) | Decidido |

## Membros

| Nome | Nº de aluno | Responsabilidade principal |
|---|---|---|
| Ellah Fleischmann | 1231478 | MySQL |
| Francisca Moreira | 1230769 | MongoDB |
| Inês Martinho | 1230806 | Qdrant (vetorial) |

## Datas

- Semana 9: sessão de discussão e feedback da Parte I (feita; versão apresentada marcada com a tag `parte1-feedback`)
- 8 de dezembro de 2026, 23:59: entrega final (relatório em ZIP + aplicação)
- Semanas 13 e 14: apresentação oral (presença obrigatória de todos os membros)

## Estrutura do repositório

```
app/repositories/   Acesso a cada base (mysql/, nosql/, vector/)
app/services/       Lógica da aplicação (embeddings, pesquisa, recomendações...)
app/ui/             Frontend (prova de conceito)
data/               Scripts de carga de dados e amostras (data/sample/)
sql/                Esquema MySQL (schema.sql)
benchmarks/         Experiências e cenários de análise de índices (resultados em benchmarks/resultados/)
docs/parte1/        Parte I: modelos de dados, arquitetura e justificações
docs/relatorio/     Relatório final (um ficheiro .md por secção, gerado em Word)
scripts/            Verificações (ligação ao MongoDB)
tests/              Testes de integração
```

## Documentação: os três README

| Ficheiro | Para que serve |
|---|---|
| `README.md` (este) | Apresentação do projeto e como correr |
| `docs/parte1/README.md` | Documento da Parte I: modelo de cada base, distribuição dos dados e arquitetura |
| `docs/relatorio/README.md` | Como escrever e gerar o relatório final em Word |

**Regra para não haver texto repetido:** o modelo de cada base (o que guarda, decisões, desempenho, escalabilidade...) escreve-se **só em `docs/parte1/`**. Em `docs/relatorio/` escreve-se apenas o que é da Parte II (implementação, queries, índices, integração). Na versão final, a secção "Modelo e decisões" de cada base é copiada de `docs/parte1/` para o relatório, uma única vez.

## Como correr

1. Copiar `.env.example` para `.env` e preencher as credenciais (o `.env` nunca vai para o repositório). As passwords do MySQL e do MongoDB Atlas pedem-se ao grupo.
2. Instalar dependências: `pip install -r requirements.txt`
3. Qdrant: o grupo usa um servidor no DEI. No `.env`: `VECTOR_HOST=vs-gate.dei.isep.ipp.pt`, `VECTOR_PORT=10466`, `VECTOR_HTTPS=true` e `VECTOR_API_KEY` (pede-se à Inês). Alternativa local:
   ```
   docker run -d --name qdrant -p 6333:6333 -v qdrant_storage:/qdrant/storage qdrant/qdrant:v1.20.0
   ```
   com `VECTOR_HOST=localhost`, `VECTOR_PORT=6333` e `VECTOR_HTTPS=false`. Das vezes seguintes basta `docker start qdrant`.
4. Criar o esquema MySQL (uma vez): o servidor MySQL do DEI tem de estar ligado (`RUNNING`, com acesso externo). Correr `sql/schema.sql` na base `smart_tourism` com o utilizador `tourism_app` (por exemplo, no DBeaver: abrir o ficheiro e executar com Alt+X).
5. Carregar os dados no MySQL (apaga e recarrega a base: 585 POIs, 2000 utilizadores e ~30 000 favoritos sintéticos):
   ```
   python -m data.carregar_mysql
   ```
   Para confirmar que o MySQL está bem: `python -m app.repositories.mysql.teste_mysql_repository` (deve dar só `OK`).
6. Carregar os dados sintéticos e coordenadas no MongoDB numa base vazia:
   ```
   python -m data.generate_mongo_data
   ```
   Por omissão, gera 2 000 perfis, 300 000 eventos e 20 000 reviews, alinhados com os utilizadores do MySQL. Para adicionar/sincronizar coordenadas e resumos sem apagar dados existentes no Atlas:
   ```
   python -m data.generate_mongo_data --sync-pois
   ```
   `--reset` apaga e recria as collections; usa-o apenas numa base de desenvolvimento/testes. `--database <nome>` seleciona uma base diferente.
7. Indexar os 585 POIs no Qdrant (só é preciso numa base vazia ou depois de mudar o modelo, porque `--recriar` apaga a coleção partilhada): `python -m app.services.poi_indexing --recriar`
8. Arrancar a aplicação: `streamlit run app/ui/inicio.py`

**Análise de índices (MySQL):**
```
python -m benchmarks.indices_mysql
python -m benchmarks.grafico_indices_mysql
```
Os resultados ficam em `benchmarks/resultados/indices_mysql.csv` e o gráfico em `docs/relatorio/img/indices_mysql.png`.

Testes e benchmarks do MongoDB:

- Ligação: `python scripts/check_mongodb_connection.py`
- Atualizar os validadores $jsonSchema depois de mudar os esquemas (precisa de dbAdmin): `python scripts/atualizar_validadores_mongodb.py`
- Testes de integração (removem os documentos da base no fim, sem apagar a base; define `MONGODB_TEST_DATABASE` para uma base temporária com permissões de escrita):
  `python -m unittest tests.test_mongodb_repository -v`
- Análise de índices: `python -m benchmarks.mongodb_indices --database smart_tourism_bench`
- Explicação detalhada das alterações e do fluxo NoSQL: [guia de implementação](docs/parte1/guia_implementacao_nosql.md).

**Análise de índices (Qdrant)** (cria duas coleções de 50 000 pontos; de preferência num Qdrant local):
```
python -m benchmarks.qdrant_indices_preparar
python -m benchmarks.qdrant_indices_medir
```

## Fluxo de trabalho

- Um branch por tarefa (por exemplo `vetorial`, `mysql-dados`) e integração no `main` por pull request revisto por outro membro.
- Mensagens de commit curtas e descritivas.
- O identificador canónico dos POIs (`poi_id`) nasce no MySQL e é reutilizado no MongoDB e no Qdrant.

## Declaração de uso de IA

O enunciado exige a declaração do uso de ferramentas de IA. A declaração está em [docs/relatorio/08_uso_ia.md](docs/relatorio/08_uso_ia.md).