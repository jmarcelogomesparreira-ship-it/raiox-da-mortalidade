"""Etapa 3 — junta óbitos + população e gera os JSON que o site lê.

Saídas em dados/:
  meta.json        grupos de causa, categorias, faixas etárias, anos, janela
  brasil.json      série do Brasil e de cada estado, idade × sexo do Brasil
  municipios.json  ranking: óbitos da janela e taxas (bruta e ajustada por idade)
  uf/XX.json       série anual e idade × sexo de cada cidade do estado (carrega sob demanda)
"""
import glob
import json
import os
import sys
from datetime import datetime, timezone

import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from causas import CATEGORIAS, FAIXAS, GRUPOS  # noqa: E402

NG, NF = len(GRUPOS), len(FAIXAS) + 1  # +1 = idade ignorada
JANELA = 5  # anos
PANDEMIA = (2020, 2021)  # pico da covid: fica fora da janela do ranking para não distorcer


def salvar(caminho, obj):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    print(f"  {caminho}: {os.path.getsize(caminho) / 1024:,.0f} KB")


def vetor(df, col="obitos"):
    v = [0] * NG
    for g, n in df.groupby("grupo")[col].sum().items():
        v[int(g)] = int(n)
    return v


def main():
    # ---------- óbitos ----------
    partes = []
    for arq in sorted(glob.glob("brutos/sim_*.csv.gz")):
        uf = arq.split("sim_")[1][:2]
        d = pd.read_csv(arq, dtype={"mun": str, "sexo": str})
        d["uf"] = uf
        partes.append(d)
    if not partes:
        raise SystemExit("Nenhum brutos/sim_*.csv.gz — rode a etapa 1")
    ob = pd.concat(partes, ignore_index=True)
    faltando = sorted(set("AC AL AM AP BA CE DF ES GO MA MG MS MT PA PB PE PI PR RJ RN RO RR RS SC SE SP TO".split()) - set(ob.uf))
    if faltando:
        print(f"ATENÇÃO: sem dados de {', '.join(faltando)} — o Brasil fica incompleto")
    print(f"Óbitos: {ob.obitos.sum():,} de {ob.ano.min()} a {ob.ano.max()}")

    situacao = ob.groupby("ano")["situacao"].agg(lambda s: "prelim" if (s == "prelim").any() else "final")
    # ano preliminar ainda muito incompleto (ex.: ano corrente pela metade) distorce as séries: fica de fora
    tot_ano = ob.groupby("ano")["obitos"].sum()
    for a in sorted(tot_ano.index):
        if situacao[a] == "prelim" and (a - 1) in tot_ano.index and tot_ano[a] < 0.9 * tot_ano[a - 1]:
            print(f"Ano {a} preliminar incompleto ({tot_ano[a]:,} óbitos) — removido")
            ob = ob[ob.ano != a]
    situacao = situacao[situacao.index.isin(ob.ano.unique())]
    anos = sorted(int(a) for a in situacao.index)
    finais = [a for a in anos if situacao[a] == "final"]
    jan = [a for a in finais if a not in PANDEMIA][-JANELA:]
    print(f"Janela do ranking: {', '.join(map(str, jan))}")

    # ---------- municípios ----------
    mun = pd.read_csv("dados_fixos/municipios.csv", dtype={"codigo_ibge": str})
    mun["mun"] = mun.codigo_ibge.str[:6]
    siglas = {11: "RO", 12: "AC", 13: "AM", 14: "RR", 15: "PA", 16: "AP", 17: "TO", 21: "MA", 22: "PI",
              23: "CE", 24: "RN", 25: "PB", 26: "PE", 27: "AL", 28: "SE", 29: "BA", 31: "MG", 32: "ES",
              33: "RJ", 35: "SP", 41: "PR", 42: "SC", 43: "RS", 50: "MS", 51: "MT", 52: "GO", 53: "DF"}
    mun["uf"] = mun.codigo_uf.map(siglas)

    # ---------- população ----------
    pop = pd.read_csv("brutos/populacao.csv", dtype={"mun": str})
    # As estimativas de 2011–2021 foram feitas antes do Censo 2022 e ficaram acima da
    # população real (o Censo contou ~10 milhões a menos). Para a série não dar um
    # "degrau" em 2022, esses anos são refeitos ligando o Censo 2010 ao Censo 2022.
    pv = pop.pivot(index="mun", columns="ano", values="pop")
    if 2010 in pv and 2022 in pv:
        for a in range(2011, 2022):
            interp = pv[2010] + (pv[2022] - pv[2010]) * (a - 2010) / 12
            # cidades criadas depois de 2010 não têm Censo 2010: ficam com a estimativa original
            pv[a] = interp.fillna(pv[a]) if a in pv else interp
        pop = pv.reset_index().melt(id_vars="mun", var_name="ano", value_name="pop").dropna()
        pop["ano"] = pop["ano"].astype(int)
    pop = pop[pop.mun.isin(mun.mun)]
    pop["uf"] = pop.mun.map(dict(zip(mun.mun, mun.uf)))
    pop_ano_mun = pop.set_index(["mun", "ano"])["pop"]
    ref_ano = jan[len(jan) // 2]
    pop_ref = pop[pop.ano == ref_ano].set_index("mun")["pop"]

    pid = pd.read_csv("brutos/pop_idade_2022.csv", dtype={"mun": str}) if os.path.exists("brutos/pop_idade_2022.csv") else pd.DataFrame()
    tem_idade = len(pid) > 1000
    print(f"População por idade disponível: {tem_idade}")

    # ---------- Brasil e estados ----------
    def serie(df):
        return {int(a): vetor(g) for a, g in df.groupby("ano")}

    def pop_serie(df):
        return {int(a): int(v) for a, v in df.groupby("ano")["pop"].sum().items() if a in anos}

    ob_jan = ob[ob.ano.isin(jan)]

    def idade_sexo(df):
        """lista esparsa [grupo, faixa, sexo(0=M,1=F,2=I), óbitos/ano]"""
        t = df.groupby(["grupo", "faixa", "sexo"])["obitos"].sum() / len(jan)
        sx = {"M": 0, "F": 1, "I": 2}
        return [[int(g), int(f), sx.get(s, 2), round(float(v), 2)] for (g, f, s), v in t.items() if v > 0]

    br = {
        "serie": serie(ob),
        "pop": pop_serie(pop),
        "idade_sexo": idade_sexo(ob_jan),
        "uf": {},
    }
    if tem_idade:
        p = pid.groupby(["faixa", "sexo"])["pop"].sum()
        br["pop_idade"] = [[int(f), 0 if s == "M" else 1, int(v)] for (f, s), v in p.items()]
    uf_de = dict(zip(mun.mun, mun.uf))
    for uf, d in ob.groupby("uf"):
        br["uf"][uf] = {"serie": serie(d), "pop": pop_serie(pop[pop.uf == uf]), "idade_sexo": idade_sexo(d[d.ano.isin(jan)])}
        if tem_idade:
            p = pid[pid.mun.map(uf_de) == uf].groupby(["faixa", "sexo"])["pop"].sum()
            br["uf"][uf]["pop_idade"] = [[int(f), 0 if s == "M" else 1, int(v)] for (f, s), v in p.items()]

    # ---------- padrão etário (Brasil 2022) para taxa ajustada ----------
    if tem_idade:
        pf_br = pid.groupby("faixa")["pop"].sum()
        peso = (pf_br / pf_br.sum()).to_dict()
        pf_mun = {m: g.droplevel(0) for m, g in pid.groupby(["mun", "faixa"])["pop"].sum().groupby(level=0)}
        pid_por_mun = {m: g for m, g in pid.groupby("mun")}

    # ---------- ranking municipal ----------
    om = ob_jan[ob_jan.mun.isin(mun.mun)]
    cont_g = om.groupby(["mun", "grupo"])["obitos"].sum().unstack(fill_value=0).reindex(columns=range(NG), fill_value=0)
    if tem_idade:
        cont_gf = {m: g.droplevel(0) for m, g in om.groupby(["mun", "grupo", "faixa"])["obitos"].sum().groupby(level=0)}
    linhas = []
    for _, m in mun.sort_values(["uf", "nome"]).iterrows():
        c = m.mun
        obg = [int(x) for x in cont_g.loc[c].tolist()] if c in cont_g.index else [0] * NG
        p = int(pop_ref.get(c, 0))
        adj = None
        if tem_idade and c in cont_g.index:
            pf = pf_mun.get(c)
            if pf is not None and pf.sum() > 0:
                sub = cont_gf[c]
                adj = []
                for g in range(NG):
                    if obg[g] == 0:
                        adj.append(0)
                        continue
                    sg = sub.loc[g] if g in sub.index.get_level_values(0) else pd.Series(dtype=float)
                    conhecido = sum(v for f, v in sg.items() if f < len(FAIXAS))
                    fator = obg[g] / conhecido if conhecido else 1
                    taxa = 0.0
                    for f, v in sg.items():
                        if f < len(FAIXAS) and pf.get(f, 0) > 0:
                            taxa += (v * fator / len(jan)) / pf[f] * 1e5 * peso.get(f, 0)
                    adj.append(round(taxa, 1))
        linhas.append([c, m.nome, m.uf, round(m.latitude, 3), round(m.longitude, 3), p, obg, adj])
    salvar("dados/municipios.json", {"janela": jan, "pop_ano": ref_ano,
                                    "campos": ["cod", "nome", "uf", "lat", "lon", "pop", "obitos_janela", "taxa_ajustada"],
                                    "linhas": linhas})

    # ---------- detalhe por estado ----------
    for uf, d in ob[ob.mun.isin(mun.mun)].groupby("uf"):
        cidades = {}
        for c, dc in d.groupby("mun"):
            s = {}
            for (a, g), n in dc.groupby(["ano", "grupo"])["obitos"].sum().items():
                s.setdefault(int(a), [0] * NG)[int(g)] = int(n)
            pp = {int(a): int(pop_ano_mun.get((c, a), 0)) for a in anos if (c, a) in pop_ano_mun.index}
            cidades[c] = {"s": s, "p": pp, "i": idade_sexo(dc[dc.ano.isin(jan)])}
            if tem_idade:
                pi = pid_por_mun.get(c, pid.iloc[0:0])
                cidades[c]["pi"] = [[int(r.faixa), 0 if r.sexo == "M" else 1, int(r.pop)] for r in pi.itertuples()]
        salvar(f"dados/uf/{uf}.json", cidades)

    # ---------- meta ----------
    salvar("dados/meta.json", {
        "gerado_em": datetime.now(timezone.utc).isoformat(timespec="minutes"),
        "anos": anos,
        "situacao": {int(a): situacao[a] for a in anos},
        "janela": jan,
        "grupos": [{"id": g[0], "nome": g[1], "cat": g[2]} for g in GRUPOS],
        "categorias": {k: {"nome": v[0], "cor": v[1]} for k, v in CATEGORIAS.items()},
        "faixas": [f[1] for f in FAIXAS] + ["Ignorada"],
        "ajuste_idade": tem_idade,
        "total_obitos": int(ob.obitos.sum()),
    })
    salvar("dados/brasil.json", br)


if __name__ == "__main__":
    main()
