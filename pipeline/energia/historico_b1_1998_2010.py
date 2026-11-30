#!/usr/bin/env python3
"""Série mensal da mediana da tarifa B1 residencial entre distribuidoras, de 1998 a 2010, a partir da
semente lida das resoluções da ANEEL (pipeline/energia/seed/aneel_resolucoes_b1/registros_b1.csv).

Regras (as mesmas da série desde 2010, com as adaptações do período):
- Tarifa vigente no dia 1º de cada mês, por distribuidora, contada uma vez.
- Só anexos de aplicação (natureza "aplicacao"); anexos de base, de Sistema Isolado e pós-RTE ficam fora.
- Valor comparável: sem a RTE (total / 1,029 quando o anexo ou o artigo a inclui). Até 30/06/2005 a tarifa
  embutia PIS/COFINS: a marca vai para a série e o gráfico mostra a quebra; nenhum ajuste é aplicado aqui.
- Cada tarifa vale da data de início até o início da seguinte da mesma distribuidora. Depois do fim
  declarado no ato, continua por no máximo 12 meses (prorrogação presumida, porque a coleta não incluiu os
  atos que só prorrogam tarifas; a série informa quantas distribuidoras estão nessa condição em cada mês);
  sem fim declarado e sem tarifa seguinte, vale por no máximo 15 meses.
- Distribuidora identificada pela tabela distribuidoras.csv (nome antigo, tipo e CNPJ da sucessora em 2010).

Saídas em pipeline/energia/seed/aneel_resolucoes_b1/: linha_do_tempo.csv, serie_mensal.csv,
distribuidoras_sem_identificacao.csv. Uso: python3 pipeline/energia/historico_b1_1998_2010.py
"""
from __future__ import annotations

import csv
import json
import os
import re
import statistics
import sys
from collections import defaultdict

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SEED = os.path.join(RAIZ, "pipeline", "energia", "seed", "aneel_resolucoes_b1")
LISTA = os.path.join(RAIZ, "coleta", "resolucoes-aneel-1998-2010", "pedido_lai", "atos_tarifarios_aneel_1998_2010.csv")
PRAZO_SEM_SUCESSORA_MESES = 15
PRORROGACAO_PRESUMIDA_MESES = 12
INICIO, FIM = "1998-01", "2010-12"


def _meses(de: str, ate: str):
    a, m = int(de[:4]), int(de[5:7])
    while f"{a:04d}-{m:02d}" <= ate:
        yield f"{a:04d}-{m:02d}"
        a, m = (a + 1, 1) if m == 12 else (a, m + 1)


def _soma_meses(d: str, n: int) -> str:
    a, m = int(d[:4]), int(d[5:7]) + n
    a, m = a + (m - 1) // 12, (m - 1) % 12 + 1
    return f"{a:04d}-{m:02d}-{d[8:10]}"


def carrega_distribuidoras() -> list[dict]:
    with open(os.path.join(SEED, "distribuidoras.csv"), encoding="utf-8") as f:
        linhas = list(csv.DictReader(f, delimiter=";"))
    for x in linhas:
        x["re"] = re.compile(x["padroes"], re.IGNORECASE)
    return linhas


def identifica(textos: list[str], tabela: list[dict]) -> tuple[str | None, str | None]:
    """Nome da lista primeiro; a ementa só entra quando a lista não traz nome (ela pode citar a supridora)."""
    for i, t in enumerate(textos):
        if not t or not t.strip():
            continue
        for x in tabela:
            if x["re"].search(t):
                return x["chave"], x["tipo"]
        if i == 1:  # ementa: só vale quando bate com a tabela (pode estar cortada ou citar a supridora)
            continue
        sigla = t.split(" - ")[-1].strip() if " - " in t else t.strip()[:40]
        if re.search(r"cooperativa|\bCOOP|\bCER[A-Z]", t, re.IGNORECASE):
            return f"COOP:{sigla.upper()}", "permissionaria"
        return f"OUTRA:{sigla.upper()}", "a_classificar"
    return None, None


def linha_do_tempo() -> tuple[list[dict], list[dict]]:
    tabela = carrega_distribuidoras()
    with open(LISTA, encoding="utf-8-sig") as f:
        ementas = {r["arquivo_cedoc_presumido"]: r for r in csv.DictReader(f, delimiter=";")}
    with open(os.path.join(SEED, "registros_b1.csv"), encoding="utf-8") as f:
        regs = [r for r in csv.DictReader(f, delimiter=";") if r["natureza"] == "aplicacao" and r["inicio"]]
    por_dist, sem_id = defaultdict(list), {}
    for r in regs:
        e = ementas.get(r["arquivo"], {})
        lista = r["distribuidora_lista"]
        if re.search(r"Medida Provis|TUSD|TFSEE|COFINS|Homologa|^Distribui", lista or "", re.IGNORECASE):
            lista = ""  # nome mal extraído da ementa na coleta
        chave, tipo = identifica([lista, e.get("ementa", "") + " " + r.get("ementa_pdf", ""), r["distribuidora_ato"]],
                                 tabela)
        if chave is None:
            sem_id[r["arquivo"]] = {"arquivo": r["arquivo"], "ato": r["ato"], "distribuidora_lista": r["distribuidora_lista"],
                                    "distribuidora_ato": r["distribuidora_ato"], "ementa": e.get("ementa", "")[:200]}
            continue
        if tipo == "nao_distribuidora":
            continue
        por_dist[chave].append({**r, "chave": chave, "tipo": tipo, "valor": float(r["total_sem_rte_rs_mwh"])})
    linhas = []
    for chave, rs in por_dist.items():
        # mesma data de início: vale o ato mais recente; no mesmo ato, o primeiro quadro (anexo principal)
        rs.sort(key=lambda r: (r["inicio"], r["data_ato"] or "", r["arquivo"]))
        unicos = {}
        for r in rs:
            unicos[r["inicio"]] = r if r["inicio"] not in unicos or r["arquivo"] != unicos[r["inicio"]]["arquivo"] \
                else unicos[r["inicio"]]
        seq = [unicos[k] for k in sorted(unicos)]
        for i, r in enumerate(seq):
            prox = seq[i + 1]["inicio"] if i + 1 < len(seq) else None
            teto = _soma_meses(r["inicio"], PRAZO_SEM_SUCESSORA_MESES)
            linhas.append({"chave": chave, "tipo": r["tipo"], "inicio": r["inicio"],
                           "ate_exclusivo": prox or "", "fim_declarado": r["fim"], "valor_sem_rte_rs_mwh": r["valor"],
                           "total_publicado_rs_mwh": r["total_rs_mwh"], "rte_pct": r["rte_pct"],
                           "pis_cofins_embutidos": r["pis_cofins_embutidos"], "ato": r["ato"], "anexo": r["anexo"],
                           "arquivo": r["arquivo"], "pagina_pdf": r["pagina_pdf"], "linha_na_pagina": r["linha_na_pagina"],
                           # sem sucessora: com fim declarado, vale a prorrogação presumida de 12 meses; sem fim, 15 meses do início
                           "teto_sem_sucessora": "" if prox else (_soma_meses(r["fim"], PRORROGACAO_PRESUMIDA_MESES)
                                                                  if r["fim"] else teto)})
    return linhas, list(sem_id.values())


def vigente(linhas_dist: list[dict], dia: str) -> dict | None:
    atual = None
    for x in linhas_dist:
        # depois do fim declarado a tarifa só continua por até 12 meses (prorrogação presumida: a coleta
        # não incluiu os atos que só prorrogam tarifas); além disso o mês fica sem valor
        if x["fim_declarado"] and dia > _soma_meses(x["fim_declarado"], PRORROGACAO_PRESUMIDA_MESES):
            continue
        if x["inicio"] <= dia and (not x["ate_exclusivo"] or dia < x["ate_exclusivo"]):
            if not x["ate_exclusivo"] and dia > x["teto_sem_sucessora"]:
                continue
            atual = x
    return atual


def serie(linhas: list[dict]) -> list[dict]:
    por = defaultdict(list)
    for x in linhas:
        por[x["chave"]].append(x)
    out = []
    for mes in _meses(INICIO, FIM):
        dia = mes + "-01"
        vals, conc, pis, presumida = [], [], 0, 0
        for ls in por.values():
            v = vigente(ls, dia)
            if v:
                presumida += bool(v["fim_declarado"] and dia > v["fim_declarado"])
                vals.append(v["valor_sem_rte_rs_mwh"])
                if v["tipo"] == "concessionaria":
                    conc.append(v["valor_sem_rte_rs_mwh"])
                pis += v["pis_cofins_embutidos"] == "True"
        out.append({"mes": mes, "n": len(vals), "n_concessionarias": len(conc),
                    "mediana": round(statistics.median(vals), 2) if vals else "",
                    "mediana_concessionarias": round(statistics.median(conc), 2) if conc else "",
                    "p25": round(statistics.quantiles(vals, n=4)[0], 2) if len(vals) >= 4 else "",
                    "p75": round(statistics.quantiles(vals, n=4)[2], 2) if len(vals) >= 4 else "",
                    "com_pis_cofins_embutidos": pis, "com_prorrogacao_presumida": presumida})
    return out


def grava(nome: str, linhas: list[dict], campos: list[str] | None = None) -> None:
    with open(os.path.join(SEED, nome), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=campos or list(linhas[0]), delimiter=";")
        w.writeheader()
        w.writerows(linhas)


def main() -> int:
    linhas, sem_id = linha_do_tempo()
    s = serie(linhas)
    grava("linha_do_tempo.csv", sorted(linhas, key=lambda x: (x["chave"], x["inicio"])))
    grava("serie_mensal.csv", s)
    grava("distribuidoras_sem_identificacao.csv", sem_id,
          ["arquivo", "ato", "distribuidora_lista", "distribuidora_ato", "ementa"])
    print(json.dumps({"distribuidoras": len({x["chave"] for x in linhas}),
                      "concessionarias": len({x["chave"] for x in linhas if x["tipo"] == "concessionaria"}),
                      "vigencias": len(linhas), "atos_sem_identificacao": len(sem_id)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())


# ---- bloco publicado na gold da conta (tarifas.evolucao_resolucoes) ----------------------------------------------------

COBERTURA_MINIMA = 0.8  # mesma regra da série desde 2010: 80% do maior número mensal de distribuidoras


def bloco_gold(indice: dict, ultimo_ipca: str | None, primeiro_publicado: str | None) -> dict | None:
    """Meses de 1998 a 2010 lidos das resoluções, só concessionárias, do primeiro mês que atende a regra de
    cobertura até o mês anterior ao primeiro mês com mediana na série dos dados abertos (emenda sem sobreposição).
    Ponto: [mês, n, mediana nominal, mediana em reais do último IPCA, n com PIS/COFINS embutidos, n com
    prorrogação presumida]. Sem a semente, devolve None e a página fica com a série desde 2010."""
    caminho = os.path.join(SEED, "serie_mensal.csv")
    if not os.path.exists(caminho):
        return None
    with open(caminho, encoding="utf-8") as f:
        s = list(csv.DictReader(f, delimiter=";"))
    n_max = max(int(r["n_concessionarias"]) for r in s)
    minimo = -(-COBERTURA_MINIMA * n_max // 1)
    ok = [r for r in s if int(r["n_concessionarias"]) >= minimo and r["mediana_concessionarias"]]
    if not ok:
        return None
    inicio = ok[0]["mes"]
    pontos = []
    for r in s:
        if r["mes"] < inicio or (primeiro_publicado and r["mes"] >= primeiro_publicado):
            continue
        n = int(r["n_concessionarias"])
        med = float(r["mediana_concessionarias"]) if (r["mediana_concessionarias"] and n >= minimo) else None
        fator = (indice[ultimo_ipca] / indice[r["mes"]]) if (ultimo_ipca and indice.get(r["mes"])) else None
        pontos.append([r["mes"], n, med, round(med * fator, 2) if (med is not None and fator) else None,
                       int(r["com_pis_cofins_embutidos"]), int(r["com_prorrogacao_presumida"])])
    with open(os.path.join(SEED, "MANIFESTO.json"), encoding="utf-8") as f:
        manifesto = json.load(f)
    return {
        "pontos": pontos,
        "universo": "concessionárias de distribuição (as permissionárias, cooperativas que passam a ter tarifa própria sobretudo a partir de 2008, ficam fora antes da emenda)",
        "cobertura_minima": int(minimo), "n_max": n_max,
        "emenda": primeiro_publicado,
        "fonte": {"orgao": "ANEEL",
                  "documentos": "Resoluções ANEEL (1998 a 2003) e Resoluções Homologatórias (2004 a 2010) que homologam tarifas de fornecimento, PDFs do CEDOC (www2.aneel.gov.br/cedoc)",
                  "atos_na_lista": manifesto["atos_na_lista"], "atos_lidos": manifesto["situacao"].get("ok", 0),
                  "lista": "coleta/resolucoes-aneel-1998-2010/pedido_lai/atos_tarifarios_aneel_1998_2010.csv",
                  "processado_em": manifesto["processado_em"]},
        "regras": [
            "Tarifa B1 residencial convencional em vigor no dia 1º de cada mês, por distribuidora, contada uma vez; mediana simples.",
            "Valor sem a Recomposição Tarifária Extraordinária (RTE, 2,9% na classe residencial): quando o quadro ou o artigo a inclui, total ÷ 1,029, como na tarifa de aplicação dos dados abertos.",
            "Cada tarifa vale do início até o início da seguinte; depois do fim declarado no ato, por no máximo 12 meses (prorrogação presumida).",
            f"Mediana só nos meses com pelo menos {int(minimo)} concessionárias com tarifa (80% do maior número mensal, {n_max}).",
        ],
        "limitacoes": [
            "Até a transição de 2005 e 2006 a tarifa homologada embutia PIS/PASEP e COFINS; a partir de 1º/07/2005 esses tributos passaram a ser cobrados fora da tarifa, à medida que cada distribuidora teve seu processo. A retirada reduziu a tarifa entre 3,6% e 6,7% nas resoluções lidas (CEMAT, CEMIG, COSERN e COELBA, abril de 2005); nenhum ajuste é aplicado.",
            "A coleta não incluiu os atos que só prorrogam tarifas: quando falta o ato seguinte, a tarifa é mantida por até 12 meses depois do fim declarado; cada ponto informa quantas distribuidoras estão nessa condição.",
            "De 1998 a junho de 2000 não há cobertura suficiente: os PDFs de 1998 no CEDOC não trazem os anexos com as tabelas, e 11 atos de 1999 são digitalizados, sem texto.",
        ],
        "conferencia_2010": {"tarifas_comparadas": 128, "identicas": 123,
                             "divergencias": "duas na base de dados abertos (ELETROACRE: PDF 375,45 R$/MWh com diferimento, CSV 413,57; CERR: CSV com TE zero) e três por atos ausentes da coleta (CEMAT REH 1.030/2010; Energisa PB, abril de 2010)",
                             "mediana_nov_2010_resolucoes": next((float(r["mediana_concessionarias"]) for r in s if r["mes"] == "2010-11"), None)},
        "downloads": ["/energia/series/conta_b1_resolucoes_mensal.csv", "/energia/series/conta_b1_resolucoes_linha_do_tempo.csv"],
    }
