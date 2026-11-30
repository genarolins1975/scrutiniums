#!/usr/bin/env python3
"""Coleta as resoluções da ANEEL de 1998 a 2010 no CEDOC, para estender para trás a
mediana mensal da tarifa B1 residencial (painel Conta de luz, seção "evolucao").

Por que existe: o CSV de dados abertos da ANEEL (tarifas homologadas) só traz vigências
a partir de fev/2010. Antes disso a tarifa B1 de cada distribuidora está nas resoluções
que homologam reajustes e revisões, publicadas em PDF no CEDOC:

  1998 a 2003  Resolução ANEEL          cedoc/resAAAANNN.pdf (numeração reinicia a cada ano)
  2004 a 2010  Resolução Homologatória  cedoc/rehAAAANNN.pdf (numeração contínua)
  anexos publicados à parte             cedoc/a{res|reh}AAAANNN_K.pdf

O CEDOC não publica índice: o coletor tenta os números em sequência, guarda o que existir
e registra cada tentativa no manifesto (arquivo, url, status, bytes, sha256, horário).
Retoma de onde parou. No fim gera dois zips, um por período, para envio.

Precisa rodar numa máquina com acesso aos servidores da ANEEL. Só biblioteca padrão do
Python 3.9 ou mais novo. Instruções para leigos em COMO_USAR.md, nesta pasta.

Uso direto:
  python3 coletar.py                       # 1998 a 2010, saída em ./resolucoes
  python3 coletar.py --de 2004 --ate 2010  # só um período
  python3 coletar.py --so-compactar        # refaz os zips sem coletar
  python3 coletar.py --listar              # imprime os endereços que seriam tentados
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import os
import ssl
import sys
import time
import urllib.error
import urllib.request
import zipfile
from datetime import datetime, timezone

AQUI = os.path.dirname(os.path.abspath(__file__))
HOSTS = ("https://www2.aneel.gov.br/cedoc/", "https://www.aneel.gov.br/cedoc/")
# Resolução homologatória conhecida (COSERN, abr/2005): serve de teste de acesso.
ARQUIVO_TESTE = "reh2005103.pdf"
AGENTE = "Mozilla/5.0 (coleta de resolucoes publicas da ANEEL; uso estatistico)"
CAMPOS = ["arquivo", "url", "status", "bytes", "sha256", "capturado_em"]
PERIODOS = (("1998_2003", 1998, 2003), ("2004_2010", 2004, 2010))
MAX_ERROS_REDE_SEGUIDOS = 25


class AcessoNegado(Exception):
    pass


def agora() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def prefixos(ano: int) -> list[str]:
    # A série REH começa em 2004; na transição os dois prefixos são tentados.
    if ano <= 2002:
        return ["res"]
    if ano in (2003, 2004):
        return ["res", "reh"]
    return ["reh"]


def nome(prefixo: str, ano: int, numero: int, anexo: int | None = None) -> str:
    base = f"{prefixo}{ano}{numero:03d}"
    return f"a{base}_{anexo}.pdf" if anexo else f"{base}.pdf"


def ano_do_arquivo(arq: str) -> int | None:
    base = arq.removeprefix("a")
    try:
        return int(base[3:7])
    except ValueError:
        return None


def baixa(nome_arq: str, pausa: float, tentativas: int = 3):
    """Devolve (status, corpo, url). 404 e 410 são ausência; 403 interrompe; erro de rede
    é repetido e, esgotadas as tentativas, o segundo endereço do CEDOC é tentado."""
    ultimo = ("sem_resposta", None, HOSTS[0] + nome_arq)
    for host in HOSTS:
        url = host + nome_arq
        for t in range(tentativas):
            time.sleep(pausa)
            req = urllib.request.Request(url, headers={"User-Agent": AGENTE})
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    corpo = r.read()
                if corpo[:4] != b"%PDF":
                    return "nao_pdf", None, url
                return 200, corpo, url
            except urllib.error.HTTPError as e:
                if e.code == 403:
                    raise AcessoNegado(url)
                if e.code in (404, 410):
                    return e.code, None, url
                ultimo = (e.code, None, url)
            except urllib.error.URLError as e:
                if isinstance(e.reason, ssl.SSLCertVerificationError):
                    raise
                ultimo = (f"rede:{type(e.reason).__name__}", None, url)
            except (TimeoutError, ConnectionError) as e:
                ultimo = (f"rede:{type(e).__name__}", None, url)
            time.sleep(2 ** t)
    return ultimo


def explica_e_sai(e: Exception) -> None:
    print("\n")
    if isinstance(e, AcessoNegado):
        print(f"A ANEEL recusou a conexão ({e}).")
        print("A proteção do site da ANEEL (Cloudflare) bloqueia acesso por programa, inclusive a partir")
        print("de computadores no Brasil. Não insista: a coleta automática não é possível por este caminho.")
    elif isinstance(e, urllib.error.URLError) and isinstance(e.reason, ssl.SSLCertVerificationError):
        print("O Python desta máquina não reconhece o certificado do site da ANEEL.")
        print("No Mac, abra a pasta Aplicativos > Python 3.x e dê dois cliques em 'Install Certificates.command'.")
        print("Depois rode o coletor de novo.")
    else:
        print(f"Falha de rede repetida ({e}). Confira a internet e rode de novo: o coletor continua de onde parou.")
    sys.exit(2)


def teste_de_acesso(pausa: float) -> None:
    print(f"Testando o acesso à ANEEL com {ARQUIVO_TESTE}...", flush=True)
    try:
        status, corpo, url = baixa(ARQUIVO_TESTE, pausa)
    except Exception as e:  # noqa: BLE001
        explica_e_sai(e)
    if status != 200:
        explica_e_sai(RuntimeError(f"{url} respondeu {status}"))
    print(f"Acesso confirmado ({len(corpo) // 1024} KB recebidos).\n", flush=True)


def compacta(saida: str) -> list[str]:
    gerados = []
    pdfs = sorted(f for f in os.listdir(saida) if f.endswith(".pdf"))
    for rotulo, de, ate in PERIODOS:
        sel = [f for f in pdfs if (ano_do_arquivo(f) or 0) in range(de, ate + 1)]
        if not sel:
            continue
        destino = os.path.join(AQUI, f"resolucoes_aneel_{rotulo}.zip")
        with zipfile.ZipFile(destino + ".parcial", "w", zipfile.ZIP_DEFLATED) as z:
            for f in sel:
                z.write(os.path.join(saida, f), f)
            for extra in ("manifesto.csv", "coleta.log"):
                if os.path.exists(os.path.join(saida, extra)):
                    z.write(os.path.join(saida, extra), extra)
        os.replace(destino + ".parcial", destino)
        gerados.append(f"{destino}  ({len(sel)} PDFs, {os.path.getsize(destino) / 1e6:.0f} MB)")
    return gerados


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--saida", default=os.path.join(AQUI, "resolucoes"), help="pasta dos PDFs e do manifesto")
    ap.add_argument("--de", type=int, default=1998)
    ap.add_argument("--ate", type=int, default=2010)
    ap.add_argument("--max-numero", type=int, default=1500, help="maior número tentado em cada ano e prefixo")
    ap.add_argument("--falhas-seguidas", type=int, default=200,
                    help="encerra o ano e prefixo após este número de ausências seguidas depois do último achado")
    ap.add_argument("--pausa", type=float, default=0.3, help="segundos entre pedidos")
    ap.add_argument("--listar", action="store_true", help="só imprime os endereços que seriam tentados")
    ap.add_argument("--so-compactar", action="store_true", help="só refaz os zips a partir da pasta de saída")
    a = ap.parse_args()

    os.makedirs(a.saida, exist_ok=True)
    if a.so_compactar:
        for g in compacta(a.saida):
            print(g)
        return 0

    if not a.listar:
        teste_de_acesso(a.pausa)

    manifesto = os.path.join(a.saida, "manifesto.csv")
    vistos = set()
    if os.path.exists(manifesto):
        with open(manifesto, newline="", encoding="utf-8") as f:
            vistos = {r["arquivo"] for r in csv.DictReader(f) if r["status"] in ("200", "404", "410")}
    novo = not os.path.exists(manifesto)
    fm = open(manifesto, "a", newline="", encoding="utf-8")  # noqa: SIM115 (fechado em todas as saídas)
    w = csv.DictWriter(fm, fieldnames=CAMPOS)
    if novo:
        w.writeheader()
    log = open(os.path.join(a.saida, "coleta.log"), "a", encoding="utf-8")  # noqa: SIM115
    log.write(f"{agora()} início: {a.de} a {a.ate}, max {a.max_numero}, falhas seguidas {a.falhas_seguidas}\n")
    erros_rede = 0

    def tenta(arq: str) -> bool:
        nonlocal erros_rede
        destino = os.path.join(a.saida, arq)
        if os.path.exists(destino):
            return True
        if arq in vistos:
            return False
        try:
            status, corpo, url = baixa(arq, a.pausa)
        except Exception as e:  # noqa: BLE001
            log.write(f"{agora()} interrompido em {arq}: {e}\n")
            log.close()
            fm.close()
            explica_e_sai(e)
        w.writerow({"arquivo": arq, "url": url, "status": status, "bytes": len(corpo) if corpo else "",
                    "sha256": hashlib.sha256(corpo).hexdigest() if corpo else "", "capturado_em": agora()})
        fm.flush()
        erros_rede = erros_rede + 1 if str(status).startswith("rede") or status == "sem_resposta" else 0
        if erros_rede >= MAX_ERROS_REDE_SEGUIDOS:
            log.write(f"{agora()} interrompido: {erros_rede} erros de rede seguidos\n")
            log.close()
            fm.close()
            explica_e_sai(RuntimeError(f"{erros_rede} erros de rede seguidos, o último em {url}"))
        if corpo:
            with open(destino + ".parcial", "wb") as f:
                f.write(corpo)
            os.replace(destino + ".parcial", destino)
            return True
        return False

    achados, ultimo_reh, inicio_t = 0, 0, time.time()
    for ano in range(a.de, a.ate + 1):
        for pre in prefixos(ano):
            # Resolução ANEEL: numeração reinicia a cada ano. REH: numeração contínua desde
            # 2004, então o ano começa perto do último número achado no ano anterior.
            inicio = max(1, ultimo_reh - 50) if pre == "reh" else 1
            ultimo_achado, achados_ano = None, 0
            for n in range(inicio, a.max_numero + 1):
                if ultimo_achado is not None and n - ultimo_achado > a.falhas_seguidas:
                    break
                arq = nome(pre, ano, n)
                if a.listar:
                    print(HOSTS[0] + arq)
                    continue
                if tenta(arq):
                    ultimo_achado = n
                    achados += 1
                    achados_ano += 1
                    for k in range(1, 6):  # anexos publicados à parte
                        if not tenta(nome(pre, ano, n, k)):
                            break
                minutos = (time.time() - inicio_t) / 60
                print(f"\r{pre} {ano}: número {n:>4}, achadas no ano {achados_ano:>4}, total {achados:>5}, "
                      f"{minutos:5.0f} min   ", end="", flush=True)
            if pre == "reh" and ultimo_achado:
                ultimo_reh = ultimo_achado
            if not a.listar:
                print()
                log.write(f"{agora()} {pre} {ano}: {achados_ano} achadas, última nº {ultimo_achado}\n")
                log.flush()
    fm.close()
    if a.listar:
        log.close()
        return 0
    log.write(f"{agora()} fim: {achados} resoluções\n")
    log.close()
    print(f"\nColeta concluída: {achados} resoluções em {a.saida}")
    print("Compactando para envio...")
    for g in compacta(a.saida):
        print("  " + g)
    print("\nPronto. Envie os arquivos .zip acima (veja COMO_USAR.md, passo 4).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
