#!/usr/bin/env python3
"""Processa em lote os PDFs das resoluções tarifárias da ANEEL de 1998 a 2010 e grava a semente versionada
da tarifa B1 residencial anterior ao CSV de dados abertos.

Entrada: pasta com os PDFs no nome original do CEDOC (resAAAANNN.pdf, rehAAAANNN.pdf) e a lista dos atos
(coleta/resolucoes-aneel-1998-2010/pedido_lai/atos_tarifarios_aneel_1998_2010.csv).

Saída (pipeline/energia/seed/aneel_resolucoes_b1/):
- registros_b1.csv: um registro por quadro B1 residencial lido, com a origem rastreável: arquivo, SHA-256,
  ato, anexo, página e linha do PDF (texto do pdftotext -layout), vigência, natureza do anexo, valores
  publicados, RTE e PIS/COFINS.
- diagnostico_atos.csv: uma linha por ato da lista, com a situação da leitura (ok, sem_quadro_b1,
  so_base, digitalizado, ausente, nao_pdf) e quantos quadros de cada natureza foram achados.
- MANIFESTO.json: data do processamento, contagens e hash da lista de entrada.

Uso: python3 pipeline/energia/resolucoes_b1_lote.py --pdf <pasta>
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sys
from collections import Counter
from datetime import datetime, timezone

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, RAIZ)

from pipeline.energia.fontes import aneel_resolucoes_tarifarias as R  # noqa: E402

LISTA = os.path.join(RAIZ, "coleta", "resolucoes-aneel-1998-2010", "pedido_lai", "atos_tarifarios_aneel_1998_2010.csv")
SAIDA = os.path.join(RAIZ, "pipeline", "energia", "seed", "aneel_resolucoes_b1")
MIN_CARACTERES = 400  # abaixo disso o PDF não tem camada de texto (digitalizado)

CAMPOS = ["arquivo", "sha256", "ato", "data_ato", "ementa_pdf", "publicado_em", "distribuidora_lista", "distribuidora_ato", "anexo",
          "natureza", "inicio", "inicio_origem", "fim", "total_rs_mwh", "tusd_rs_mwh", "te_rs_mwh", "rte_pct",
          "rte_origem", "total_sem_rte_rs_mwh", "pis_cofins_embutidos", "confere_soma", "pagina_pdf",
          "linha_na_pagina"]
CAMPOS_DIAG = ["arquivo", "ano", "tipo_ato", "numero", "distribuidora_lista", "situacao", "paginas_texto",
               "quadros_b1", "aplicacao", "base", "outros", "observacao"]


def sha256(caminho: str) -> str:
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def processa(pasta: str, saida: str, cache_txt: str | None = None) -> dict:
    with open(LISTA, encoding="utf-8-sig") as f:
        lista = list(csv.DictReader(f, delimiter=";"))
    registros, diag = [], []
    for item in lista:
        arq = item["arquivo_cedoc_presumido"]
        base = {"arquivo": arq, "ano": item["ano"], "tipo_ato": item["tipo_ato"], "numero": item["numero"],
                "distribuidora_lista": item["distribuidora_segundo_a_ementa"], "paginas_texto": "", "quadros_b1": 0,
                "aplicacao": 0, "base": 0, "outros": 0, "observacao": ""}
        caminho = os.path.join(pasta, arq)
        if not os.path.exists(caminho):
            diag.append({**base, "situacao": "ausente"})
            continue
        with open(caminho, "rb") as f:
            if f.read(4) != b"%PDF":
                diag.append({**base, "situacao": "nao_pdf"})
                continue
        cache = os.path.join(cache_txt, arq[:-4] + ".txt") if cache_txt else None
        if cache and os.path.exists(cache):
            with open(cache, encoding="utf-8") as f:
                texto = f.read()
        else:
            texto = R.texto_do_pdf(caminho)
        paginas = texto.count("\f") + 1
        if len(texto.strip()) < MIN_CARACTERES:
            diag.append({**base, "situacao": "digitalizado", "paginas_texto": paginas,
                         "observacao": "sem camada de texto: transcrição visual"})
            continue
        try:
            ato = R.le_ato(texto)
            regs = R.registros_b1(ato)
        except Exception as e:  # noqa: BLE001 (registrado no diagnóstico, sem número inventado)
            diag.append({**base, "situacao": "erro_leitura", "paginas_texto": paginas,
                         "observacao": f"{type(e).__name__}: {e}"[:200]})
            continue
        h = sha256(caminho)
        for r in regs:
            # identificação do ato pela lista (o cabeçalho do PDF pode citar outro ato)
            rotulo = f"{'REH' if item['tipo_ato'].startswith('Resolução Homologatória') else 'RES'} {int(item['numero'])}/{item['ano']}"
            registros.append({"arquivo": arq, "sha256": h, "ato": rotulo, "data_ato": r["data_ato"] or item["data"],
                              "ementa_pdf": ato.ementa[:300],
                              "publicado_em": ato.publicado_em, "distribuidora_lista": base["distribuidora_lista"],
                              "distribuidora_ato": r["distribuidora"], **{k: r[k] for k in CAMPOS[8:]}})
        nat = Counter(r["natureza"] for r in regs)
        n_apl = nat["aplicacao"]
        n_base = nat["base_economica"] + nat["base_sem_vigencia"]
        situacao = ("sem_quadro_b1" if not regs else "ok" if n_apl else "so_base" if n_base else "sem_vigencia")
        diag.append({**base, "situacao": situacao, "paginas_texto": paginas, "quadros_b1": len(regs),
                     "aplicacao": n_apl, "base": n_base, "outros": len(regs) - n_apl - n_base})

    os.makedirs(saida, exist_ok=True)
    with open(os.path.join(saida, "registros_b1.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CAMPOS, delimiter=";")
        w.writeheader()
        w.writerows(registros)
    with open(os.path.join(saida, "diagnostico_atos.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CAMPOS_DIAG, delimiter=";")
        w.writeheader()
        w.writerows(diag)
    resumo = {
        "processado_em": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "lista": os.path.relpath(LISTA, RAIZ), "lista_sha256": sha256(LISTA),
        "atos_na_lista": len(lista), "situacao": dict(Counter(d["situacao"] for d in diag)),
        "registros_b1": len(registros),
        "registros_por_natureza": dict(Counter(r["natureza"] for r in registros)),
        "soma_tusd_te_divergente": sum(1 for r in registros if r["confere_soma"] is False),
        "fonte": "Resoluções ANEEL (1998 a 2003) e Resoluções Homologatórias (2004 a 2010), PDFs do CEDOC",
    }
    with open(os.path.join(saida, "MANIFESTO.json"), "w", encoding="utf-8") as f:
        json.dump(resumo, f, ensure_ascii=False, indent=2)
    return resumo


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pdf", required=True, help="pasta com os PDFs no nome original do CEDOC")
    ap.add_argument("--saida", default=SAIDA)
    ap.add_argument("--cache-txt", help="pasta com o texto já extraído (pdftotext -layout), um .txt por PDF")
    a = ap.parse_args()
    print(json.dumps(processa(a.pdf, a.saida, a.cache_txt), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
