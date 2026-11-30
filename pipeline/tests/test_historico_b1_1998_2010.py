"""Série da mediana B1 de 1998 a 2010 lida das resoluções da ANEEL: conferências sobre a semente versionada
(pipeline/energia/seed/aneel_resolucoes_b1). Sem rede e sem os PDFs."""
from __future__ import annotations

import csv
import json
import math
import os
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SEED = os.path.join(RAIZ, "pipeline", "energia", "seed", "aneel_resolucoes_b1")
GOLD = os.path.join(RAIZ, "public", "energia", "gold", "conta.json")


def _csv(nome: str) -> list[dict]:
    with open(os.path.join(SEED, nome), encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter=";"))


class TestSerieResolucoes(unittest.TestCase):
    def test_cobertura_desde_julho_de_2000(self):
        s = _csv("serie_mensal.csv")
        n_max = max(int(r["n_concessionarias"]) for r in s)
        minimo = math.ceil(0.8 * n_max)
        ok = [r["mes"] for r in s if int(r["n_concessionarias"]) >= minimo]
        self.assertEqual(ok[0], "2000-07")
        self.assertEqual([r["mes"] for r in s if r["mes"] >= ok[0] and int(r["n_concessionarias"]) < minimo], [])

    def test_emenda_com_a_serie_publicada_em_novembro_de_2010(self):
        s = {r["mes"]: r for r in _csv("serie_mensal.csv")}
        with open(GOLD, encoding="utf-8") as f:
            ev = {r[0]: r for r in json.load(f)["tarifas"]["evolucao"]}
        # conjuntos diferentes (só concessionárias, lidas das resoluções, contra todas as distribuidoras do CSV):
        # o degrau na emenda tem de ficar abaixo de 1%
        self.assertLess(abs(float(s["2010-11"]["mediana_concessionarias"]) / ev["2010-11"][2] - 1), 0.01)

    def test_cada_vigencia_rastreavel(self):
        for x in _csv("linha_do_tempo.csv"):
            self.assertTrue(x["arquivo"] and x["ato"] and x["pagina_pdf"] and x["linha_na_pagina"], x)
            self.assertGreater(float(x["valor_sem_rte_rs_mwh"]), 0, x)

    def test_ultima_tarifa_com_fim_declarado_tem_a_prorrogacao_presumida(self):
        # achado da revisão do PR 428: sem sucessora, o teto é o fim declarado mais 12 meses, não o próprio fim
        for x in _csv("linha_do_tempo.csv"):
            if not x["ate_exclusivo"] and x["fim_declarado"]:
                a, m = int(x["fim_declarado"][:4]), int(x["fim_declarado"][5:7]) + 12
                a, m = a + (m - 1) // 12, (m - 1) % 12 + 1
                self.assertEqual(x["teto_sem_sucessora"], f"{a:04d}-{m:02d}-{x['fim_declarado'][8:10]}", x)

    def test_soma_tusd_te(self):
        self.assertEqual([r["arquivo"] for r in _csv("registros_b1.csv") if r["confere_soma"] == "False"], [])


if __name__ == "__main__":
    unittest.main()
