#!/usr/bin/env python3
"""Confere os PDFs baixados à mão em ./pdf contra a lista dos 1.095 atos e os envia ao GitHub num branch
temporário (dados/resolucoes-aneel-pdf), sem mexer no branch de trabalho nem nos arquivos da pasta.

O commit é montado com um índice temporário do git (plumbing): a árvore do commit contém só a pasta pdf e o
relatório da conferência. Cada execução substitui o branch temporário pelo conjunto atual de PDFs.
Uso: dois cliques em enviar_pdfs.command, ou python3 enviar_pdfs.py [--sem-enviar]
"""
from __future__ import annotations

import csv
import hashlib
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

AQUI = os.path.dirname(os.path.abspath(__file__))
PASTA = os.path.join(AQUI, "pdf")
LISTA = os.path.join(AQUI, "pedido_lai", "atos_tarifarios_aneel_1998_2010.csv")
BRANCH = "dados/resolucoes-aneel-pdf"
# Safari acrescenta "-2", " 2" ou "(1)" quando o mesmo arquivo é baixado de novo
_DUPLICATA = re.compile(r"^(a?re[sh]\d{7,8}(?:_\d)?)(?:-\d+| \d+| ?\(\d+\))\.pdf$", re.IGNORECASE)


def git(*args: str, env: dict | None = None) -> str:
    r = subprocess.run(["git", *args], cwd=AQUI, capture_output=True, text=True, env=env, check=False)
    if r.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} falhou:\n{r.stderr.strip()}")
    return r.stdout.strip()


def confere() -> tuple[list[str], str]:
    with open(LISTA, encoding="utf-8-sig") as f:
        esperados = {r["arquivo_cedoc_presumido"]: r for r in csv.DictReader(f, delimiter=";")}
    os.makedirs(PASTA, exist_ok=True)
    validos, nao_pdf, duplicatas, fora_da_lista = [], [], [], []
    for nome in sorted(os.listdir(PASTA)):
        caminho = os.path.join(PASTA, nome)
        if not os.path.isfile(caminho) or nome.startswith("."):
            continue
        if _DUPLICATA.match(nome):
            duplicatas.append(nome)
            continue
        if not nome.lower().endswith(".pdf"):
            fora_da_lista.append(nome)
            continue
        with open(caminho, "rb") as f:
            if f.read(4) != b"%PDF":
                nao_pdf.append(nome)
                continue
        validos.append(nome)
        if nome not in esperados and not nome.startswith("a"):
            fora_da_lista.append(nome)
    principais = {n for n in validos if n in esperados}
    faltam = sorted(set(esperados) - principais)
    agora = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    linhas = [f"# Conferência dos PDFs baixados à mão ({agora})", "",
              f"Atos na lista: {len(esperados)}", f"PDFs válidos da lista: {len(principais)}",
              f"Faltam: {len(faltam)}", f"Arquivos que não são PDF (provável página de erro): {len(nao_pdf)}",
              f"Duplicatas ignoradas: {len(duplicatas)}", f"Fora da lista (enviados assim mesmo): {len(fora_da_lista)}",
              "", "## Por ano", "", "ano;na_lista;baixados"]
    for ano in sorted({r["ano"] for r in esperados.values()}):
        na = [k for k, r in esperados.items() if r["ano"] == ano]
        linhas.append(f"{ano};{len(na)};{sum(1 for k in na if k in principais)}")
    for titulo, itens in (("Não são PDF", nao_pdf), ("Fora da lista", fora_da_lista), ("Faltam", faltam)):
        linhas += ["", f"## {titulo}", ""] + (itens or ["nenhum"])
    linhas += ["", "## SHA-256", ""]
    for n in validos:
        with open(os.path.join(PASTA, n), "rb") as f:
            linhas.append(f"{hashlib.sha256(f.read()).hexdigest()}  {n}")
    print("\n".join(linhas[:linhas.index("## Não são PDF") - 1]))
    return validos, "\n".join(linhas) + "\n"


def envia(validos: list[str], relatorio: str) -> None:
    raiz = git("rev-parse", "--show-toplevel")
    rel = os.path.relpath(AQUI, raiz)
    with open(os.path.join(PASTA, "CONFERENCIA.md"), "w", encoding="utf-8") as f:
        f.write(relatorio)
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, GIT_INDEX_FILE=os.path.join(tmp, "indice"))
        caminhos = [os.path.join(rel, "pdf", n) for n in [*validos, "CONFERENCIA.md"]]
        for i in range(0, len(caminhos), 200):
            subprocess.run(["git", "add", "-f", "--", *caminhos[i:i + 200]], cwd=raiz, check=True, env=env)
        arvore = subprocess.run(["git", "write-tree"], cwd=raiz, capture_output=True, text=True, check=True,
                                env=env).stdout.strip()
    msg = (f"Dados: {len(validos)} PDFs de resoluções tarifárias da ANEEL baixados à mão\n\n"
           "Branch temporário de depósito, sem histórico do projeto; conferência em pdf/CONFERENCIA.md.")
    # commit-tree exige identidade; num clone sem user.name/user.email configurados usa um rótulo genérico
    ident = dict(os.environ)
    for var, cfg, padrao in (("GIT_AUTHOR_NAME", "user.name", "Coleta manual"),
                             ("GIT_AUTHOR_EMAIL", "user.email", "coleta@localhost")):
        r = subprocess.run(["git", "config", cfg], cwd=raiz, capture_output=True, text=True, check=False)
        if not r.stdout.strip():
            ident[var] = padrao
            ident[var.replace("AUTHOR", "COMMITTER")] = padrao
    commit = git("commit-tree", arvore, "-m", msg, env=ident)
    print(f"\nEnviando {len(validos)} PDFs para o branch {BRANCH} (pode levar alguns minutos)...")
    r = subprocess.run(["git", "push", "--force", "origin", f"{commit}:refs/heads/{BRANCH}"], cwd=raiz, check=False)
    if r.returncode != 0:
        raise SystemExit("O envio falhou. Confira a internet e o login do GitHub e rode de novo.")
    print(f"\nPronto: {len(validos)} PDFs no branch {BRANCH}. Avise na conversa com o Claude.")


def main() -> int:
    validos, relatorio = confere()
    if not validos:
        print(f"\nNenhum PDF em {PASTA}. Confira o local de download do Safari (passo 1 da página).")
        return 1
    if "--sem-enviar" in sys.argv:
        return 0
    envia(validos, relatorio)
    return 0


if __name__ == "__main__":
    sys.exit(main())
