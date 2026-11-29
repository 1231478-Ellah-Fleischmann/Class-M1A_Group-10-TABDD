"""Junta os POIs de teste e os lotes gerados com IA num único ficheiro: data/pois.json.

- Os 80 POIs de teste (data/sample/pois_teste_modelos.json) mantêm os ids 1 a 80
  e são completados com data/lotes/completar_80.json (morada, coordenadas, preço).
- Os POIs dos lotes (data/lotes/<cidade>.json) recebem ids a partir do 81.
- Valida tudo antes de escrever. Se houver erros, mostra-os e NÃO escreve o ficheiro.

Correr a partir da raiz do repositório:
    python -m data.juntar_pois
"""

import json
import math
from collections import Counter
from pathlib import Path

TESTE = Path("data/sample/pois_teste_modelos.json")
COMPLETAR = Path("data/lotes/completar_80.json")
PASTA_LOTES = Path("data/lotes")
SAIDA = Path("data/pois.json")

CAMPOS = ["id", "nome", "cidade", "categoria", "morada", "latitude", "longitude",
          "preco_medio", "descricao"]
CATEGORIAS = {"museu", "monumento", "restaurante", "parque", "praia", "café", "igreja",
              "atividade", "miradouro", "mercado", "bar"}

# Centro de cada cidade (latitude, longitude), para verificar as coordenadas
CENTROS = {
    "Porto": (41.1496, -8.6109), "Lisboa": (38.7223, -9.1393), "Braga": (41.5454, -8.4265),
    "Coimbra": (40.2033, -8.4103), "Aveiro": (40.6405, -8.6538),
    "Guimarães": (41.4425, -8.2918), "Sintra": (38.8029, -9.3817),
    "Évora": (38.5714, -7.9135), "Faro": (37.0194, -7.9322), "Lagos": (37.1028, -8.6731),
    "Viana do Castelo": (41.6932, -8.8329),
}
DISTANCIA_MAXIMA_KM = 20


def ler(caminho: Path) -> list[dict]:
    with open(caminho, encoding="utf-8") as f:
        return json.load(f)


def distancia_km(lat1, lon1, lat2, lon2) -> float:
    """Distância aproximada em km (suficiente para distâncias pequenas)."""
    dx = (lon1 - lon2) * math.cos(math.radians(lat1)) * 111
    dy = (lat1 - lat2) * 111
    return math.hypot(dx, dy)


def validar(pois: list[dict]) -> list[str]:
    erros = []
    for p in pois:
        nome = f"id {p.get('id')} ({p.get('nome')})"
        em_falta = [c for c in CAMPOS if p.get(c) in (None, "")]
        if em_falta:
            erros.append(f"{nome}: campos em falta {em_falta}")
            continue
        if p["categoria"] not in CATEGORIAS:
            erros.append(f"{nome}: categoria inválida '{p['categoria']}'")
        if p["cidade"] not in CENTROS:
            erros.append(f"{nome}: cidade desconhecida '{p['cidade']}'")
            continue
        if not isinstance(p["preco_medio"], (int, float)) or p["preco_medio"] < 0:
            erros.append(f"{nome}: preço inválido {p['preco_medio']}")
        d = distancia_km(p["latitude"], p["longitude"], *CENTROS[p["cidade"]])
        if d > DISTANCIA_MAXIMA_KM:
            erros.append(f"{nome}: a {d:.0f} km do centro de {p['cidade']}")

    repetidos = [k for k, n in Counter((p["cidade"], p["nome"]) for p in pois).items() if n > 1]
    for cidade, nome in repetidos:
        erros.append(f"nome repetido em {cidade}: {nome}")
    if len({p["id"] for p in pois}) != len(pois):
        erros.append("há ids repetidos")
    return erros


if __name__ == "__main__":
    # 1. Os 80 de teste, completados com morada, coordenadas e preço
    extra = {p["id"]: p for p in ler(COMPLETAR)}
    pois = []
    for p in ler(TESTE):
        pois.append({**p, **extra.get(p["id"], {})})

    # 2. Os lotes das cidades, com ids a partir do 81 (ficheiros por ordem alfabética)
    proximo_id = max(p["id"] for p in pois) + 1
    for ficheiro in sorted(PASTA_LOTES.glob("*.json")):
        if ficheiro == COMPLETAR:
            continue
        lote = ler(ficheiro)
        for p in lote:
            pois.append({"id": proximo_id, **{k: v for k, v in p.items() if k != "id"}})
            proximo_id += 1
        print(f"{ficheiro.name:<25} {len(lote):>3} POIs")

    # 3. Pôr os campos sempre pela mesma ordem
    pois = [{c: p.get(c) for c in CAMPOS} for p in pois]

    # 4. Validar e só escrever se estiver tudo bem
    erros = validar(pois)
    if erros:
        print(f"\n{len(erros)} erro(s) encontrados. O ficheiro NÃO foi escrito:")
        for e in erros:
            print("  -", e)
        raise SystemExit(1)

    with open(SAIDA, "w", encoding="utf-8") as f:
        json.dump(pois, f, ensure_ascii=False, indent=2)

    print(f"\n{len(pois)} POIs escritos em {SAIDA}")
    print("Por cidade:   ", dict(Counter(p["cidade"] for p in pois)))
    print("Por categoria:", dict(Counter(p["categoria"] for p in pois)))