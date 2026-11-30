#!/usr/bin/env python3
"""Coleta as resoluções da ANEEL de 1998 a 2010 no CEDOC, para estender para trás a
mediana mensal da tarifa B1 residencial (painel Conta de luz, seção "evolucao").

Por que existe: o CSV de dados abertos da ANEEL (tarifas homologadas) só traz vigências
a partir de fev/2010. Antes disso a tarifa B1 de cada distribuidora está nas resoluções
que homologam reajustes e revisões, publicadas em PDF no CEDOC:

  1998 a 2003  Resolução ANEEL          cedoc/resAAAANNN.pdf
  2004 a 2010  Resolução Homologatória  cedoc/rehAAAANNN.pdf (anexos em arehAAAANNN_K.pdf)

O CEDOC não publica índice; o script tenta os números em sequência, guarda o que existir
e registra cada tentativa num manifesto (url, status, bytes, sha256, horário). Retoma de
onde parou: arquivo já baixado não é pedido de novo.

Precisa rodar numa máquina com acesso aos servidores da ANEEL (a ANEEL recusa conexões de
data centers fora do Brasil). Só biblioteca padrão do Python 3.9+.

Uso:
  python3 scripts/energia_baixar_resolucoes_tarifarias.py --saida ~/aneel_resolucoes
  python3 scripts/energia_baixar_resolucoes_tarifarias.py --saida ~/aneel_resolucoes --de 2004 --ate 2010
  python3 scripts/energia_baixar_resolucoes_tarifarias.py --saida ~/aneel_resolucoes --listar

Ao final, compacte a pasta (zip) para o processamento: a extração das tabelas B1, a
conferência e a série ficam no pipeline (pipeline/energia).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

HOSTS = ("https://www2.aneel.gov.br/cedoc/", "https://www.aneel.gov.br/cedoc/")
AGENTE = "Mozilla/5.0 (coleta de resolucoes publicas; uso estatistico)"
CAMPOS = ["arquivo", "url", "status", "bytes", "sha256", "capturado_em"]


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


def baixa(nome_arq: str, pausa: float, tentativas: int = 3):
    """Devolve (status, corpo, url). 404 e 410 são ausência e encerram; erro de rede é
    repetido e, esgotadas as tentativas, o segundo endereço do CEDOC é tentado."""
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
                if e.code in (403, 404, 410):
                    return e.code, None, url
                ultimo = (e.code, None, url)
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                ultimo = (f"rede:{type(e).__name__}", None, url)
            time.sleep(2 ** t)
    return ultimo


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--saida", required=True, help="pasta de destino dos PDFs e do manifesto")
    ap.add_argument("--de", type=int, default=1998)
    ap.add_argument("--ate", type=int, default=2010)
    ap.add_argument("--max-numero", type=int, default=1500, help="maior número tentado em cada ano e prefixo")
    ap.add_argument("--falhas-seguidas", type=int, default=200,
                    help="encerra o ano e prefixo após este número de ausências seguidas depois do último achado")
    ap.add_argument("--pausa", type=float, default=0.3, help="segundos entre pedidos")
    ap.add_argument("--listar", action="store_true", help="só imprime as URLs que seriam tentadas")
    a = ap.parse_args()

    os.makedirs(a.saida, exist_ok=True)
    manifesto = os.path.join(a.saida, "manifesto.csv")
    vistos = set()
    if os.path.exists(manifesto):
        with open(manifesto, newline="", encoding="utf-8") as f:
            vistos = {(r["arquivo"]) for r in csv.DictReader(f) if r["status"] in ("200", "404", "410")}
    novo = not os.path.exists(manifesto)
    fm = open(manifesto, "a", newline="", encoding="utf-8")
    w = csv.DictWriter(fm, fieldnames=CAMPOS)
    if novo:
        w.writeheader()

    def registra(arq, status, url, corpo=None):
        w.writerow({"arquivo": arq, "url": url, "status": status, "bytes": len(corpo) if corpo else "",
                    "sha256": hashlib.sha256(corpo).hexdigest() if corpo else "",
                    "capturado_em": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
        fm.flush()

    def tenta(arq):
        destino = os.path.join(a.saida, arq)
        if os.path.exists(destino):
            return True
        if arq in vistos:
            return False
        status, corpo, url = baixa(arq, a.pausa)
        if status == 403:
            print(f"\n403 em {url}: a ANEEL recusou a conexão desta máquina. Interrompido.", file=sys.stderr)
            sys.exit(2)
        registra(arq, status, url, corpo)
        if corpo:
            with open(destino + ".parcial", "wb") as f:
                f.write(corpo)
            os.replace(destino + ".parcial", destino)
            return True
        return False

    achados, ultimo_reh = 0, 0
    for ano in range(a.de, a.ate + 1):
        for pre in prefixos(ano):
            # Resolução ANEEL: numeração reinicia a cada ano. REH: numeração contínua desde
            # 2004, então o ano começa perto do último número achado no ano anterior.
            inicio = max(1, ultimo_reh - 50) if pre == "reh" else 1
            ultimo_achado = None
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
                    for k in range(1, 6):  # anexos publicados à parte
                        if not tenta(nome(pre, ano, n, k)):
                            break
                print(f"\r{pre}{ano}: número {n}, último achado {ultimo_achado}, total {achados}   ", end="", flush=True)
            if pre == "reh" and ultimo_achado:
                ultimo_reh = ultimo_achado
            if not a.listar:
                print()
    fm.close()
    if not a.listar:
        print(f"Concluído: {achados} resoluções em {a.saida}. Manifesto: {manifesto}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
