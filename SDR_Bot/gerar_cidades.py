"""Gera frontend/public/cidades.json: todos os municípios, com UF, população (Censo 2022) e capital.

Rodar só quando o IBGE atualizar os dados: venv/bin/python gerar_cidades.py
Formato compacto: [nome, uf, populacao, capital(0/1)], do mais populoso ao menos.
"""

import json
import os

import requests

CAPITAIS = {1100205, 1200401, 1302603, 1400100, 1501402, 1600303, 1721000, 2111300, 2211001,
            2304400, 2408102, 2507507, 2611606, 2704302, 2800308, 2927408, 3106200, 3205309,
            3304557, 3550308, 4106902, 4205407, 4314902, 5002704, 5103403, 5208707, 5300108}


def main():
    municipios = requests.get("https://servicodados.ibge.gov.br/api/v1/localidades/municipios?view=nivelado",
                              timeout=60).json()
    pop = {int(r["D1C"]): int(r["V"]) for r in requests.get(
        "https://apisidra.ibge.gov.br/values/t/4709/n6/all/v/93/p/2022", timeout=120).json()[1:]
        if r["V"].isdigit()}
    cidades = [[m["municipio-nome"], m["UF-sigla"], pop.get(m["municipio-id"], 0),
                int(m["municipio-id"] in CAPITAIS)] for m in municipios]
    cidades.sort(key=lambda c: -c[2])
    assert sum(c[3] for c in cidades) == 27, "faltou alguma capital"
    destino = os.path.join(os.path.dirname(os.path.abspath(__file__)), "frontend", "public", "cidades.json")
    with open(destino, "w", encoding="utf-8") as f:
        json.dump(cidades, f, ensure_ascii=False, separators=(",", ":"))
    print(f"{len(cidades)} cidades -> {destino}")


if __name__ == "__main__":
    main()
