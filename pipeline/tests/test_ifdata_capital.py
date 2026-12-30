"""Capital do IF.data (interface): cada conglomerado fica em uma só instituição, mesmo quando o Resumo chega depois."""
import json
import sqlite3
import unittest
from unittest import mock

from pipeline.sources import ifdata_ui

CFG = {"ifdata": {"ui_base": "https://exemplo", "anomes_candidates": ["202609"]}}
CORPO = json.dumps({"values": [
    {"e": 1000084813, "v": [{"i": 79650, "v": 5724475814.98}, {"i": 79664, "v": 0.1661}]},
    {"e": 12345678, "v": [{"i": 79650, "v": 10.0}, {"i": 79664, "v": 0}]},
]}).encode()


class CapitalIfdataTest(unittest.TestCase):
    def setUp(self):
        self.con = sqlite3.connect(":memory:")
        self.con.executescript("""
            CREATE TABLE institutions(cod_inst TEXT PRIMARY KEY, cod_congl_prud TEXT);
            CREATE TABLE institution_metrics(cod_inst TEXT, anomes TEXT, metric TEXT, value REAL, source_report TEXT,
                                             bronze_sha TEXT, PRIMARY KEY(cod_inst, anomes, metric));
            INSERT INTO institutions VALUES('C0052182','C0084813'),('08561701','C0084813');
        """)

    def coleta(self, corpo=CORPO):
        with mock.patch.object(ifdata_ui.common, "http_get", return_value=(corpo, {})), \
             mock.patch.object(ifdata_ui.common, "save_bronze", return_value=("f", "s")), \
             mock.patch.object(ifdata_ui.common, "record_lineage"):
            return ifdata_ui.collect(self.con, CFG)

    def donos(self):
        return [r[0] for r in self.con.execute(
            "SELECT cod_inst FROM institution_metrics WHERE metric='rwa' AND value > 100 ORDER BY 1")]

    def test_resumo_posterior_muda_o_dono_sem_duplicar_o_capital(self):
        self.coleta()  # capital antes do Resumo: ninguém tem ativo no período
        self.assertEqual(self.donos(), ["C0052182"])
        self.con.execute("INSERT INTO institution_metrics VALUES('C0052182','202609','ativo_total',49.8,'Resumo','x')")
        self.con.execute("INSERT INTO institution_metrics VALUES('08561701','202609','ativo_total',69.6,'Resumo','x')")
        self.coleta()
        self.assertEqual(self.donos(), ["08561701"])
        # o que veio de outro relatório não é tocado, e zero segue ausência
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM institution_metrics WHERE source_report='Resumo'").fetchone()[0], 2)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM institution_metrics WHERE metric='indice_basileia'").fetchone()[0], 1)

    def test_resposta_vazia_ou_com_erro_preserva_o_que_havia(self):
        self.coleta()
        self.coleta(b'{"values": []}')
        self.coleta(b"Erro interno")
        self.assertEqual(self.donos(), ["C0052182"])

    def test_valor_ou_entidade_invalida_preserva_a_edicao_anterior(self):
        self.coleta()
        antes = self.con.execute("SELECT * FROM institution_metrics ORDER BY 1, 3").fetchall()
        bom = {"e": 12345678, "v": [{"i": 79650, "v": 99.0}]}
        for ruim in ({"e": 87654321, "v": [{"i": 79650, "v": "n/d"}]}, {"e": "x", "v": []}):
            self.assertFalse(self.coleta(json.dumps({"values": [bom, ruim]}).encode())[0]["ok"])
            self.assertEqual(self.con.execute("SELECT * FROM institution_metrics ORDER BY 1, 3").fetchall(), antes)


if __name__ == "__main__":
    unittest.main()
