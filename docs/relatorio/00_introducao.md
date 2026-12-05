# Introdução

## Contexto e objetivos

Este relatório descreve a Smart Tourism Platform, uma aplicação de turismo desenvolvida na unidade curricular de Tópicos Avançados de Bases de Dados. O objetivo do projeto é aplicar persistência poliglota: usar, na mesma aplicação, bases de dados de paradigmas diferentes (relacional, NoSQL e vetorial), cada uma para o tipo de dados e de consulta em que é mais adequada, e integrá-las de forma coerente.

A aplicação permite:

- pesquisar locais em linguagem natural (por exemplo, "museus perto do rio no Porto");
- ver a página de cada local, com avaliações, locais semelhantes e locais próximos;
- explorar os locais num mapa;
- guardar favoritos, avaliar locais e consultar o histórico no perfil;
- receber recomendações personalizadas.

## Âmbito

O dataset tem 585 pontos de interesse (POIs) em 11 cidades portuguesas (Aveiro, Braga, Coimbra, Évora, Faro, Guimarães, Lagos, Lisboa, Porto, Sintra e Viana do Castelo), divididos por 11 categorias: atividade, bar, café, igreja, mercado, miradouro, monumento, museu, parque, praia e restaurante. Os utilizadores, favoritos, avaliações e interações são dados sintéticos, gerados por scripts com semente fixa, para ter volume suficiente para analisar índices.

## Tecnologias

| Camada | Tecnologia | Papel |
|---|---|---|
| Relacional | MySQL 8.0 (servidor do DEI) | Utilizadores, destinos, categorias, dados estruturados dos POIs e favoritos |
| NoSQL | MongoDB Atlas | Perfis e preferências, histórico de interações, avaliações e comentários, localização (GeoJSON) |
| Vetorial | Qdrant 1.20 (servidor do DEI) | Embeddings dos POIs para pesquisa semântica e recomendações |
| Embeddings | `intfloat/multilingual-e5-small` | Converte texto em vetores de 384 dimensões |
| Aplicação | Python e Streamlit | Serviços que coordenam as três bases e interface web |

## Organização do grupo

| Membro | Responsabilidade principal |
|---|---|
| Ellah Fleischmann (1231478) | MySQL: modelo relacional, repositório, carga de dados e análise de índices |
| Francisca Moreira (1230769) | MongoDB: modelo de documentos, repositório, dados sintéticos e análise de índices |
| Inês Martinho (1230806) | Qdrant: embeddings, pesquisa semântica, recomendações e análise de índices; aplicação Streamlit e integração dos serviços |

A arquitetura, a integração e o relatório foram discutidos por todo o grupo. O código foi integrado através de pull requests no GitHub.

## Estrutura do relatório

O capítulo 2 descreve as revisões à Parte I depois da sessão de feedback. Os capítulos 3 a 5 apresentam cada base de dados (modelo, implementação e consultas principais). O capítulo 6 descreve a arquitetura e a integração entre as bases e o capítulo 7 a análise de índices. O capítulo 8 apresenta as conclusões e o capítulo 9 a declaração de uso de IA.