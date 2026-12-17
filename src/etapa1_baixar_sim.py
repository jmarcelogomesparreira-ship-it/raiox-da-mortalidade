"""Etapa 1 — baixa os óbitos do SIM (DATASUS) de um estado e agrega.

Uso: python src/etapa1_baixar_sim.py MG

Para cada ano disponível no FTP do DATASUS (dados finais e preliminares),
baixa o arquivo DO{UF}{ANO}.dbc, lê linha por linha (uma linha = uma
declaração de óbito) e conta os óbitos por:
    ano × município de residência × grupo de causa × faixa etária × sexo
O arquivo bruto é apagado logo depois — só o resumo fica.
Saída: brutos/sim_{UF}.csv.gz
"""
import ftplib
import gzip
import os
import re
import signal
import sys
import time
from collections import Counter

from dbfread import DBF
from pyreaddbc import dbc2dbf

sys.path.insert(0, os.path.dirname(__file__))
from causas import FAIXA_IGN, classificar3, faixa_idade  # noqa: E402

HOST = "ftp.datasus.gov.br"
PASTAS = {
    "final": "/dissemin/publicos/SIM/CID10/DORES",
    "prelim": "/dissemin/publicos/SIM/PRELIM/DORES",
}
ANO_MIN = 1996


class Demorou(Exception):
    """O FTP do DATASUS às vezes trava sem dar erro; o alarme corta a espera."""


def _alarme(*_):
    raise Demorou("o DATASUS parou de responder")


signal.signal(signal.SIGALRM, _alarme)


def conectar():
    for tentativa in range(8):
        try:
            signal.alarm(240)
            ftp = ftplib.FTP(HOST, timeout=180)
            ftp.login()
            signal.alarm(0)
            return ftp
        except Exception as e:  # noqa: BLE001
            signal.alarm(0)
            print(f"  conexão falhou ({e}); tentando de novo…", flush=True)
            time.sleep(15 * (tentativa + 1))
    raise SystemExit("Não consegui conectar ao FTP do DATASUS")


def nlst(ftp, pasta):
    """Lista a pasta do FTP, reconectando se o DATASUS demorar."""
    for tentativa in range(6):
        try:
            signal.alarm(300)
            nomes = ftp.nlst(pasta)
            signal.alarm(0)
            return ftp, nomes
        except (Demorou, *ftplib.all_errors) as e:
            signal.alarm(0)
            print(f"  listagem de {pasta} falhou ({e}); tentando de novo…", flush=True)
            time.sleep(15 * (tentativa + 1))
            try:
                ftp.close()
            except Exception:  # noqa: BLE001
                pass
            ftp = conectar()
    raise SystemExit(f"Não consegui listar {pasta}")


def listar(ftp, uf):
    """Devolve ftp, {ano: (situacao, caminho)} — dado final tem prioridade."""
    achados = {}
    for situacao in ("prelim", "final"):  # final sobrescreve prelim
        ftp, nomes = nlst(ftp, PASTAS[situacao])
        for caminho in nomes:
            nome = caminho.rsplit("/", 1)[-1].upper()
            m = re.fullmatch(rf"DO{uf}(\d{{4}})\.DBC", nome)
            if m and int(m.group(1)) >= ANO_MIN:
                achados[int(m.group(1))] = (situacao, f"{PASTAS[situacao]}/{caminho.rsplit('/', 1)[-1]}")
    return ftp, achados


def baixar(ftp, caminho, destino):
    """Baixa um arquivo; se o DATASUS travar no meio, desiste em 10 min e tenta de novo."""
    for tentativa in range(6):
        try:
            signal.alarm(600)
            with open(destino, "wb") as f:
                ftp.retrbinary(f"RETR {caminho}", f.write)
            signal.alarm(0)
            return ftp
        except (Demorou, *ftplib.all_errors) as e:
            signal.alarm(0)
            print(f"  download falhou ({e}); reconectando…", flush=True)
            time.sleep(10 * (tentativa + 1))
            try:
                ftp.close()
            except Exception:  # noqa: BLE001
                pass
            ftp = conectar()
    raise SystemExit(f"Falhou: {caminho}")


def idade_em_anos(valor):
    """Campo IDADE do SIM: 1º dígito = unidade (0-3 menos de 1 ano, 4 anos, 5 = 100+)."""
    s = str(valor or "").strip()
    if not s.isdigit():
        return None
    s = s.zfill(3)
    unidade, v = s[0], int(s[1:3])
    if unidade in "0123":
        return 0
    if unidade == "4":
        return v
    if unidade == "5":
        return 100 + v
    return None


def sexo(valor):
    s = str(valor or "").strip().upper()
    if s in ("1", "M"):
        return "M"
    if s in ("2", "F"):
        return "F"
    return "I"


def processar(dbf_path, ano):
    cont = Counter()
    cache_causa = {}
    for r in DBF(dbf_path, encoding="latin-1", char_decode_errors="ignore", load=False):
        mun = str(r.get("CODMUNRES") or "").strip()[:6]
        if len(mun) != 6 or not mun.isdigit() or mun.endswith("0000"):
            mun = "ign"
        causa = str(r.get("CAUSABAS") or "").strip().upper()
        chave = causa[:4]
        g = cache_causa.get(chave)
        if g is None:
            g = cache_causa[chave] = classificar3(causa[:3], ano, causa[:4])
        anos = idade_em_anos(r.get("IDADE"))
        fx = faixa_idade(anos) if anos is not None else FAIXA_IGN
        cont[(mun, g, fx, sexo(r.get("SEXO")))] += 1
    return cont


def main(uf):
    uf = uf.upper()
    os.makedirs("brutos", exist_ok=True)
    ftp = conectar()
    ftp, anos = listar(ftp, uf)
    if not anos:
        raise SystemExit(f"Nenhum arquivo encontrado para {uf}")
    print(f"{uf}: {len(anos)} anos — {min(anos)} a {max(anos)}", flush=True)
    saida = f"brutos/sim_{uf}.csv.gz"
    total = 0
    with gzip.open(saida, "wt", encoding="utf-8") as out:
        out.write("ano,situacao,mun,grupo,faixa,sexo,obitos\n")
        for ano in sorted(anos):
            situacao, caminho = anos[ano]
            dbc, dbf = f"/tmp/DO{uf}{ano}.dbc", f"/tmp/DO{uf}{ano}.dbf"
            t0 = time.time()
            ftp = baixar(ftp, caminho, dbc)
            dbc2dbf(dbc, dbf)
            cont = processar(dbf, ano)
            os.remove(dbc)
            os.remove(dbf)
            n = sum(cont.values())
            total += n
            for (mun, g, fx, sx), v in sorted(cont.items()):
                out.write(f"{ano},{situacao},{mun},{g},{fx},{sx},{v}\n")
            print(f"  {ano} ({situacao}): {n:,} óbitos em {time.time() - t0:.0f}s", flush=True)
    print(f"{uf} pronto: {total:,} óbitos → {saida}")


if __name__ == "__main__":
    main(sys.argv[1])
