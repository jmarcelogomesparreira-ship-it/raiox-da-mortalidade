"""Etapa 2 — população dos municípios (IBGE/SIDRA).

Para comparar cidades grandes e pequenas, a gente usa TAXA: óbitos por
100 mil habitantes. Para isso precisa da população de cada cidade em cada ano.

1. População total por ano: estimativas anuais (tabela 6579), Censo 2010
   e Censo 2022. Os anos sem número oficial são preenchidos por interpolação.
2. População por idade e sexo do Censo 2022 (tabela 9514) — serve para a
   "taxa ajustada por idade" (cidade com muito idoso não sai prejudicada).

Saídas: brutos/populacao.csv  (mun, ano, pop)
        brutos/pop_idade_2022.csv (mun, faixa, sexo, pop)
"""
import json
import os
import re
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(__file__))
from causas import faixa_idade  # noqa: E402

SIDRA = "https://apisidra.ibge.gov.br/values"
API3 = "https://servicodados.ibge.gov.br/api/v3/agregados"
UFS = [11, 12, 13, 14, 15, 16, 17, 21, 22, 23, 24, 25, 26, 27, 28, 29,
       31, 32, 33, 35, 41, 42, 43, 50, 51, 52, 53]


def get_json(url, tentativas=5):
    for t in range(tentativas):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "raiox-da-mortalidade"})
            with urllib.request.urlopen(req, timeout=300) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:  # noqa: BLE001
            print(f"  falhou ({e}) {url[:110]}", flush=True)
            time.sleep(8 * (t + 1))
    return None


def sidra(caminho):
    """Consulta a API SIDRA e devolve lista de dicts com nomes legíveis."""
    dados = get_json(f"{SIDRA}/{caminho}")
    if not dados or not isinstance(dados, list) or len(dados) < 2:
        return []
    cab = dados[0]
    return [{cab[k]: v for k, v in linha.items()} for linha in dados[1:]]


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def populacao_total():
    pops = {}  # (mun6, ano) -> pop
    # a API SIDRA recusa consultas com mais de ~100 mil valores: estimativas vão estado por estado
    consultas = [(f"estimativas UF {uf}", f"t/6579/n6/in%20n3%20{uf}/v/9324/p/all") for uf in UFS] + [
        ("censo 2022", "t/4709/n6/all/v/93/p/all"),
        ("censo 2010", "t/1378/n6/all/v/93/p/all/c1/0/c2/0/c287/0/c455/0"),
        ("censo 2000/2010", "t/200/n6/all/v/93/p/all/c2/0/c1/0/c58/0"),
    ]
    for nome, q in consultas:
        n = 0
        for linha in sidra(q):
            mun = str(linha.get("Município (Código)", ""))[:6]
            ano = linha.get("Ano (Código)") or linha.get("Ano")
            v = num(linha.get("Valor"))
            if len(mun) == 6 and ano and str(ano).isdigit() and v:
                pops.setdefault((mun, int(ano)), v)
                n += 1
        print(f"  {nome}: {n:,} valores", flush=True)
    return pops


def interpolar(pops, ano_ini=1996, ano_fim=2030):
    por_mun = {}
    for (mun, ano), v in pops.items():
        por_mun.setdefault(mun, {})[ano] = v
    linhas = []
    for mun, serie in por_mun.items():
        anos = sorted(serie)
        for ano in range(ano_ini, ano_fim + 1):
            if ano in serie:
                v = serie[ano]
            elif ano < anos[0]:
                v = serie[anos[0]]
            elif ano > anos[-1]:
                v = serie[anos[-1]]
            else:
                a = max(x for x in anos if x < ano)
                b = min(x for x in anos if x > ano)
                v = serie[a] + (serie[b] - serie[a]) * (ano - a) / (b - a)
            linhas.append((mun, ano, round(v)))
    return linhas


def populacao_idade_2022():
    """Censo 2022 por idade simples e sexo, estado por estado."""
    meta = get_json(f"{API3}/9514/metadados")
    if not meta:
        return []
    classif = {c["id"]: c for c in meta.get("classificacoes", [])}
    print("  classificações da 9514:", {k: v["nome"] for k, v in classif.items()}, flush=True)
    id_idade = next((k for k, v in classif.items() if v["nome"].lower() == "idade"), None)
    id_sexo = next((k for k, v in classif.items() if v["nome"].lower() == "sexo"), None)
    if not id_idade or not id_sexo:
        print("  não achei idade/sexo na tabela 9514 — pulando ajuste por idade")
        return []
    # categorias de idade simples: "0 ano", "1 ano", ..., "100 anos ou mais"
    idades = {}
    for cat in classif[id_idade]["categorias"]:
        nome = cat["nome"].lower().strip()
        m = re.fullmatch(r"(\d+) anos?(?: ou mais)?", nome)
        if m:
            idades[cat["id"]] = int(m.group(1))
        elif nome == "menos de 1 ano":
            idades[cat["id"]] = 0
    print("  categorias de sexo:", [c["nome"] for c in classif[id_sexo]["categorias"]], flush=True)
    sexos = {}
    for c in classif[id_sexo]["categorias"]:
        n = c["nome"].lower().strip()
        if n.startswith(("homen", "homem", "masc")):
            sexos[c["id"]] = "M"
        elif n.startswith(("mulher", "fem")):
            sexos[c["id"]] = "F"
    print(f"  {len(idades)} idades simples, sexos {sexos}", flush=True)
    outras = [k for k in classif if k not in (id_idade, id_sexo)]
    total_outras = "".join(f"/c{k}/" + str(next((c["id"] for c in classif[k]["categorias"]
                                                    if c["nome"].lower() == "total"), 0)) for k in outras)
    cats_idade = ",".join(str(i) for i in idades)
    acum = {}
    for uf in UFS:
        for id_sx, sx in sexos.items():
            q = (f"t/9514/n6/in%20n3%20{uf}/v/93/p/2022/c{id_sexo}/{id_sx}"
                 f"/c{id_idade}/{cats_idade}{total_outras}")
            linhas = sidra(q)
            for linha in linhas:
                mun = str(linha.get("Município (Código)", ""))[:6]
                cod_idade = next((linha[k] for k in linha if k.endswith("(Código)") and linha[k] and
                                  int(linha[k]) in idades and "Idade" in k), None)
                v = num(linha.get("Valor"))
                if cod_idade is None or v is None:
                    continue
                fx = faixa_idade(idades[int(cod_idade)])
                acum[(mun, fx, sx)] = acum.get((mun, fx, sx), 0) + v
            print(f"  UF {uf} {sx}: {len(linhas):,} linhas", flush=True)
    return [(m, f, s, round(v)) for (m, f, s), v in acum.items()]


def main():
    os.makedirs("brutos", exist_ok=True)
    print("População total…", flush=True)
    linhas = interpolar(populacao_total())
    with open("brutos/populacao.csv", "w") as f:
        f.write("mun,ano,pop\n")
        f.writelines(f"{m},{a},{p}\n" for m, a, p in linhas)
    print(f"  {len(linhas):,} linhas gravadas", flush=True)
    if not linhas:
        raise SystemExit("Sem população — algo mudou na API do IBGE")
    print("População por idade (Censo 2022)…", flush=True)
    idade = populacao_idade_2022()
    with open("brutos/pop_idade_2022.csv", "w") as f:
        f.write("mun,faixa,sexo,pop\n")
        f.writelines(f"{m},{fx},{s},{p}\n" for m, fx, s, p in idade)
    print(f"  {len(idade):,} linhas gravadas")


if __name__ == "__main__":
    main()
