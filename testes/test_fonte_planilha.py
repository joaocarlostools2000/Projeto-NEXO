"""Testes da fonte Excel padrão e do fallback CSV do NEXO."""
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import main
from nucleo.importacao import modelo_xlsx, prever_importacao


class TestFontePlanilha(unittest.TestCase):
    def test_planilha_padrao_e_fonte_principal(self):
        with patch.dict(os.environ, {"NEXO_BANCO": "local"}):
            contas, transacoes = main.carregar_dados()
        self.assertEqual(len(contas), 40)
        self.assertEqual(len(transacoes), 160)
        conta = next(c for c in contas if c["id_conta"] == "C025")
        self.assertEqual(conta["id_conta"], "C025")

    def test_fallback_csv_quando_xlsx_nao_existe(self):
        with tempfile.TemporaryDirectory() as temporario:
            pasta = Path(temporario)
            shutil.copy(main.DADOS / "contas.csv", pasta / "contas.csv")
            shutil.copy(main.DADOS / "transacoes.csv", pasta / "transacoes.csv")
            with patch.dict(os.environ, {"NEXO_BANCO": "local"}), \
                 patch.object(main, "DADOS", pasta), \
                 patch.object(main, "PLANILHA_PADRAO", pasta / "ausente.xlsx"):
                contas, transacoes = main.carregar_dados()
        self.assertEqual((len(contas), len(transacoes)), (40, 160))

    def test_modelo_de_importacao_gera_planilha_valida(self):
        resultado = prever_importacao("modelo.xlsx", modelo_xlsx())
        self.assertTrue(resultado["valido"], resultado["erros_transacoes"])
        self.assertEqual(resultado["resumo"]["contas"], 2)
        self.assertEqual(resultado["resumo"]["transacoes"], 1)


if __name__ == "__main__":
    unittest.main()
