"""Leitura das resoluções tarifárias da ANEEL anteriores a 2010 (tarifa B1 residencial).

Fixtures: texto (pdftotext -layout) de treze resoluções (1998 a 2010) do CEDOC baixadas à mão em
30/11/2026, porque o site bloqueia acesso por programa. Os valores esperados foram
conferidos linha a linha no PDF; a REH 968/2010 confere também com o CSV de dados abertos.
"""
from __future__ import annotations

import json
import os
import sys
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, RAIZ)

from pipeline.energia.fontes import aneel_resolucoes_tarifarias as R  # noqa: E402

FIX = os.path.join(RAIZ, "pipeline", "tests", "fixtures", "aneel_resolucoes")
HIST = os.path.join(RAIZ, "public", "energia", "series", "conta_historico_b1.json")


def _registros(nome: str) -> list[dict]:
    with open(os.path.join(FIX, nome + ".txt"), encoding="utf-8") as f:
        return R.registros_b1(R.le_ato(f.read()))


def _chave(r: dict) -> tuple:
    return (r["anexo"], r["natureza"], r["inicio"], r["fim"], r["total_rs_mwh"], r["tusd_rs_mwh"], r["te_rs_mwh"],
            r["rte_pct"], r["pis_cofins_embutidos"])


class TestLeituraB1(unittest.TestCase):
    def test_coelba_2005_rte_e_pis_cofins(self):
        rs = _registros("reh2005107")
        self.assertEqual([_chave(r) for r in rs], [
            ("I-A", "aplicacao", "2005-04-22", "2005-06-30", 367.29, 252.72, 114.57, 2.9, True),
            ("II-A", "aplicacao", "2005-07-01", "2006-04-21", 342.60, 236.58, 106.02, 2.9, False),
            ("III", "base_economica", None, None, 311.52, 215.12, 96.40, None, None),
        ])
        self.assertEqual(rs[0]["distribuidora"], "COELBA")
        self.assertEqual(rs[1]["total_sem_rte_rs_mwh"], 332.94)

    def test_cemat_2005_sistema_isolado_e_pos_rte(self):
        rs = _registros("reh2005084")
        self.assertEqual([(r["anexo"], r["natureza"], r["total_rs_mwh"]) for r in rs], [
            ("I-A", "aplicacao", 344.98), ("II-A", "aplicacao", 332.62), ("III", "base_economica", 306.05),
            ("IV", "aplicacao_sistema_isolado", 335.26), ("V", "aplicacao_sistema_isolado", 323.24),
            ("VI", "apos_fim_rte", 323.24),
        ])
        # Conferência independente da RTE: a tarifa do Sistema Isolado (sem RTE) é a do
        # Interligado dividida por 1,029, com diferença de arredondamento de até 1 centavo.
        self.assertAlmostEqual(rs[0]["total_sem_rte_rs_mwh"], rs[3]["total_rs_mwh"], delta=0.011)
        self.assertAlmostEqual(rs[1]["total_sem_rte_rs_mwh"], rs[4]["total_rs_mwh"], delta=0.011)

    def test_cemig_e_cosern_2005(self):
        self.assertEqual([_chave(r) for r in _registros("reh2005087")], [
            ("I-A", "aplicacao", "2005-04-08", "2005-06-30", 406.36, 286.45, 119.91, 2.9, True),
            ("II-A", "aplicacao", "2005-07-01", "2006-04-07", 386.72, 274.37, 112.35, 2.9, False),
            ("III", "base_economica", None, None, 341.98, 242.63, 99.35, None, None),
        ])
        self.assertEqual([_chave(r) for r in _registros("reh2005103")], [
            ("I-A", "aplicacao", "2005-04-22", "2005-06-30", 298.43, 197.56, 100.87, 2.9, True),
            ("II-A", "aplicacao", "2005-07-01", "2006-04-21", 279.57, 185.22, 94.35, 2.9, False),
            ("III", "base_economica", None, None, 253.97, 168.26, 85.71, None, None),
        ])

    def test_1998_vigencia_pela_publicacao(self):
        rs = _registros("res1998113")
        self.assertEqual([(r["anexo"], r["natureza"], r["inicio"], r["inicio_origem"], r["total_rs_mwh"],
                           r["distribuidora"]) for r in rs],
                         [("I", "aplicacao", "1998-04-16", "publicacao", 133.02, "CEMIG")])

    def test_1999_dois_anexos_na_mesma_frase(self):
        rs = _registros("res1999312")
        self.assertEqual([(r["anexo"], r["natureza"], r["inicio"], r["total_rs_mwh"]) for r in rs],
                         [("I", "aplicacao", "1999-11-07", 181.65), ("II", "aplicacao", "2000-06-10", 177.66)])
        self.assertEqual(rs[0]["distribuidora"], "LIGHT")

    def test_2000_ano_sem_preposicao(self):
        rs = _registros("res2000580")
        self.assertEqual([(r["anexo"], r["natureza"], r["inicio"], r["fim"], r["total_rs_mwh"]) for r in rs], [
            ("I", "aplicacao", "2000-12-31", "2001-02-06", 201.19),
            ("II", "aplicacao", "2001-02-07", "2001-12-30", 204.50),
            ("III", "base_economica", "2001-12-31", None, 203.65),
        ])

    def test_leiaute_ate_2003_valor_unico(self):
        rs = _registros("res2001159")
        self.assertEqual([(r["anexo"], r["natureza"], r["inicio"], r["fim"], r["total_rs_mwh"], r["tusd_rs_mwh"],
                           r["rte_pct"], r["pis_cofins_embutidos"]) for r in rs], [
            ("I", "aplicacao", "2001-04-22", "2002-04-21", 185.75, None, None, True),
            ("II", "base_economica", "2002-04-22", None, 185.17, None, None, True),
        ])
        self.assertEqual(rs[0]["distribuidora"], "COELBA")

    def test_rte_declarada_no_artigo_2002(self):
        rs = _registros("res2002176")
        self.assertEqual((rs[0]["anexo"], rs[0]["inicio"], rs[0]["fim"], rs[0]["total_rs_mwh"]),
                         ("I", "2002-04-08", "2003-04-07", 238.70))
        self.assertEqual((rs[0]["rte_pct"], rs[0]["rte_origem"], rs[0]["total_sem_rte_rs_mwh"]), (2.9, "artigo", 231.97))
        # Anexo II "não contemplam a aludida recomposição": base, sem RTE
        self.assertEqual((rs[1]["natureza"], rs[1]["rte_pct"], rs[1]["total_rs_mwh"]), ("base_economica", None, 229.10))

    def test_forcel_e_cemar_2006(self):
        self.assertEqual([_chave(r) for r in _registros("reh2006366")], [
            ("I", "aplicacao", "2006-08-26", "2007-08-25", 352.69, 255.34, 97.35, None, False),
            ("II", "base_economica", "2007-08-26", None, 336.29, 243.47, 92.82, None, False),
        ])
        self.assertEqual([_chave(r) for r in _registros("reh2006369")], [
            ("I", "aplicacao", "2006-08-28", "2007-08-27", 364.43, 280.94, 83.49, None, False),
            ("II", "base_economica", "2007-08-28", None, 350.09, 269.89, 80.20, None, False),
        ])

    def test_light_2009_tabela_so_de_base(self):
        rs = _registros("reh2009891")
        self.assertEqual(len(rs), 1)
        self.assertEqual(rs[0]["natureza"], "base_sem_vigencia")
        self.assertEqual(rs[0]["total_rs_mwh"], 296.20)

    def test_soma_tusd_te(self):
        for nome in ("reh2005084", "reh2005087", "reh2005103", "reh2005107", "reh2006366", "reh2006369",
                     "reh2009891", "reh2010968"):
            for r in _registros(nome):
                self.assertTrue(r["confere_soma"], (nome, r["anexo"]))

    def test_coelce_2010_confere_com_dados_abertos(self):
        r = next(x for x in _registros("reh2010968") if x["natureza"] == "aplicacao")
        self.assertEqual((r["inicio"], r["total_rs_mwh"], r["tusd_rs_mwh"], r["te_rs_mwh"]),
                         ("2010-04-22", 401.99, 273.78, 128.21))
        if not os.path.exists(HIST):
            self.skipTest("série publicada ausente")
        with open(HIST, encoding="utf-8") as f:
            vig = json.load(f)["distribuidoras"]["07047251000170"]["vigencias"]
        inicio, _, ato, te, tusd, total = vig[0]
        self.assertEqual((inicio, ato, te, tusd, total), ("2010-04-22", "REH 968/2010", 128.21, 273.78, 401.99))


if __name__ == "__main__":
    unittest.main()
