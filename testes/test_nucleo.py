"""Testes unitários dos módulos puros do NEXO."""
import unittest

from nucleo.analise import calcular, validar_dados
from nucleo.bancario import atribuir_instituicoes, avaliar_transacao, validar_regras
from nucleo.comparacao import comparar, compacto
from nucleo.configuracao import carregar_configuracao, modo_banco
from nucleo.importacao import prever_importacao, LIMITE_BYTES
from nucleo.relatorio import relatorio_analise, relatorio_comparacao, AVISO_METODOLOGICO
from nucleo.risco import avaliar_risco, validar_parametros

class TesteNucleo(unittest.TestCase):
    def setUp(self):
        contas_raw = [
            {"id_conta": "C001", "tipo_titular": "Pessoa Física", "data_abertura": "2020-01-01"},
            {"id_conta": "C002", "tipo_titular": "Pessoa Jurídica", "data_abertura": "2020-01-01"},
            {"id_conta": "C003", "tipo_titular": "Pessoa Física", "data_abertura": "2020-01-01"},
            {"id_conta": "C004", "tipo_titular": "Conta Digital", "data_abertura": "2020-01-01"},
        ]
        tx_raw = [
            {"id_transacao": "T001", "conta_origem": "C001", "conta_destino": "C002",
             "valor": "100.00", "data": "2026-11-02", "hora": "21:00", "tipo_transacao": "Transferência"},
            {"id_transacao": "T002", "conta_origem": "C002", "conta_destino": "C003",
             "valor": "95.00", "data": "2026-11-03", "hora": "10:00", "tipo_transacao": "PIX"},
            {"id_transacao": "T003", "conta_origem": "C003", "conta_destino": "C004",
             "valor": "80.00", "data": "2026-11-04", "hora": "10:00", "tipo_transacao": "TED"},
        ]
        self.contas, self.transacoes = validar_dados(contas_raw, tx_raw)
        self.resultado = calcular(self.contas, self.transacoes)

    def test_motor_preserva_transacoes_e_comunidades(self):
        self.assertEqual(self.resultado["dashboard"]["total_transacoes"], 3)
        membros = [x for grupo in self.resultado["comunidades"] for x in grupo["contas"]]
        self.assertEqual(set(membros), {"C001", "C002", "C003", "C004"})
        self.assertEqual(len(self.resultado["espectral"]["autovalores"]), 4)

    def test_bancos_iguais_em_transferencia(self):
        bancos = atribuir_instituicoes(self.contas, self.transacoes)
        self.assertEqual(bancos["C001"], bancos["C002"])
        self.assertEqual(bancos, atribuir_instituicoes(self.contas, self.transacoes))

    def test_regra_bancaria_bloqueia_ted_fim_de_semana(self):
        bancos = atribuir_instituicoes(self.contas, self.transacoes)
        tx = {"de": "C001", "para": "C003", "valor": 10, "data": "2026-11-01",
              "hora": "12:00", "tipo": "TED"}
        resultado = avaliar_transacao(tx, self.contas, bancos)
        self.assertFalse(resultado["valida"])
        self.assertIn("ted_dia_util", [r["regra"] for r in resultado["regras_acionadas"]])

    def test_risco_com_evidencias_explicaveis(self):
        risco = avaliar_risco(self.resultado)
        self.assertEqual(len(risco["contas"]), 4)
        self.assertTrue(all("evidencias" in c and 0 <= c["pontos"] <= 100 for c in risco["contas"]))
        self.assertIn("não detectam", risco["aviso"])

    def test_comparacao_por_membros(self):
        outro = calcular(self.contas, self.transacoes + [{
            "id": "T004", "de": "C004", "para": "C001", "valor": 12.0, "centavos": 1200,
            "data": "2026-11-05", "hora": "11:00", "tipo": "PIX"
        }])
        resultado = comparar(self.resultado, outro)
        self.assertEqual(resultado["contas_comparadas"], 4)
        self.assertEqual(resultado["delta_transacoes"], 1)
        self.assertEqual(compacto(resultado)["contas_comparadas"], 4)

    def test_relatorios_estruturados_e_aviso(self):
        risco = avaliar_risco(self.resultado)
        rel = relatorio_analise(self.resultado, risco)
        self.assertEqual(rel["tipo"], "analise")
        self.assertTrue(any(b["tipo"] == "tabela" for b in rel["blocos"]))
        self.assertIn("não detectam nem comprovam fraude", rel["aviso"])
        comp = comparar(self.resultado, self.resultado)
        self.assertEqual(relatorio_comparacao(comp)["tipo"], "comparacao")
        self.assertTrue(AVISO_METODOLOGICO)

    def test_validacao_de_parametros(self):
        self.assertEqual(validar_parametros({"fan_in_min": 4})["fan_in_min"], 4)
        with self.assertRaises(ValueError):
            validar_parametros({"parametro_inexistente": 1})
        with self.assertRaises(ValueError):
            validar_regras({"pix_24h": {"acao": "ignorar"}})

    def test_importacao_csv_com_anonimizacao(self):
        csv = ("id_transacao,conta_origem,conta_destino,valor,data,hora,tipo_transacao\n"
               "X1,conta-A,conta-B,100.00,2026-11-02,10:30,PIX\n").encode()
        previa = prever_importacao("transacoes.csv", csv, mascarar=True)
        self.assertTrue(previa["valido"])
        self.assertEqual(previa["resumo"]["contas"], 2)
        self.assertEqual(previa["transacoes"][0]["id_transacao"], "T0001")
        self.assertEqual(previa["transacoes"][0]["conta_origem"], "C001")
        self.assertEqual(previa["cabecalhos"]["transacoes"][0], "id_transacao")
        csv_custom = ("ref,origem,destino,montante,dia,horario,modalidade\\n"
                      "X2,conta-C,conta-D,75.00,2026-11-02,11:00,PIX\\n").encode()
        mapa = {"id_transacao":"ref", "conta_origem":"origem", "conta_destino":"destino",
                "valor":"montante", "data":"dia", "hora":"horario", "tipo_transacao":"modalidade"}
        previa_custom = prever_importacao("custom.csv", csv_custom, mapeamento=mapa)
        self.assertTrue(previa_custom["valido"])
        self.assertEqual(previa_custom["transacoes"][0]["id_transacao"], "X2")
        with self.assertRaises(ValueError):
            prever_importacao("transacoes.csv", b"x" * (LIMITE_BYTES + 1))

    def test_precedencia_configuracao(self):
        cfg = carregar_configuracao(raiz=".", ambiente={"NEXO_BANCO": "local", "DB_HOST": "servidor"})
        self.assertEqual(modo_banco(cfg), "sqlite")

if __name__ == "__main__":
    unittest.main()
