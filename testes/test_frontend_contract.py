"""Contratos estáticos da integração do grafo e dos módulos frontend."""
import hashlib
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]


class TestContratoGrafoFrontend(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = (RAIZ / "templates" / "index.html").read_text(encoding="utf-8")
        cls.app = (RAIZ / "static" / "app.js").read_text(encoding="utf-8")
        cls.grafo = (RAIZ / "static" / "js" / "grafo.js").read_text(encoding="utf-8")
        cls.rede = (RAIZ / "static" / "js" / "rede.js").read_text(encoding="utf-8")
        cls.vendor = RAIZ / "static" / "vendor" / "cytoscape" / "cytoscape.esm.min.mjs"
        cls.checksum = RAIZ / "static" / "vendor" / "cytoscape" / "cytoscape.esm.min.mjs.sha256"

    def test_controles_e_seletores_publicos(self):
        for seletor in (
            'id="graph"', 'id="buscaConta"', 'id="grafoInfo"', 'id="minimapa"',
            'id="corPor"', 'id="paleta"', 'id="focoCom"', 'id="legenda"',
            'id="zIn"', 'id="zOut"', 'id="zFit"', 'id="periodStart"', 'id="periodEnd"', 'id="txMax"', 'id="txContaStatus"',
            'id="txDataInicio"', 'id="txDataFim"', 'id="txContaAberta"', 'id="txRepasse"', 'id="txBanco"',
            'id="simulationLabel"', 'id="animGrafo"', 'id="grafoCom"', 'id="casosBody"', 'id="contasResumo"',
        ):
            self.assertIn(seletor, self.html)
        self.assertIn("<canvas", self.html)
        self.assertIn('id="graph" role="img"', self.html)

    def test_dependencia_carregada_sob_demanda(self):
        self.assertIn('await import("./grafo.js")', self.rede)
        self.assertIn('if(grafo) return grafo;', self.rede)
        self.assertIn('import("../vendor/cytoscape/cytoscape.esm.min.mjs")', self.grafo)
        self.assertIn('container.cy = cy', self.grafo)
        animacao = (RAIZ / "static" / "js" / "rede-animacao.js").read_text(encoding="utf-8")
        self.assertIn('await import("../vendor/cytoscape/cytoscape.esm.min.mjs")', animacao)
        self.assertIn('container.cy=cy', animacao)

    def test_paleta_formas_e_interacoes(self):
        for termo in ('daltonismo', 'ellipse', 'dragfree',
                      'desenharMinimapa', 'target-arrow-shape'):
            self.assertIn(termo, self.grafo)

    def test_modulos_extraidos_estao_integrados(self):
        for modulo in ("relatorios.js", "detalhe-conta.js", "administracao.js", "arquitetura.js"):
            self.assertIn(f'./js/{modulo}', self.app)
        self.assertIn('const {usuarios, auditoria} = criarAdministracao', self.app)
        self.assertNotIn('const usuarios = (() => {', self.app)
        extra = (RAIZ / "static" / "extra.js").read_text(encoding="utf-8")
        risco = (RAIZ / "static" / "js" / "risco.js").read_text(encoding="utf-8")
        self.assertIn('import {criarRisco}', extra)
        self.assertIn('import {criarCenarios}', extra)
        self.assertIn('import {criarImportacao}', extra)
        self.assertIn('import {criarConfiguracoesExtra}', extra)
        self.assertIn('import {criarSegurancaConta}', extra)
        self.assertIn('import {criarAnimacaoRede}', extra)
        self.assertIn('animacaoRede.init()', extra)
        self.assertIn('risco.carregar()', extra)
        self.assertIn('export function criarRisco', risco)
        self.assertIn('if(!pode("investigar"))', risco)
        workflow = (RAIZ / ".github" / "workflows" / "testes.yml").read_text(encoding="utf-8")
        self.assertIn("static/js/administracao.js", workflow)
        self.assertIn("static/js/risco.js", workflow)
        self.assertIn("static/js/cenarios.js", workflow)
        cenarios = (RAIZ / "static" / "js" / "cenarios.js").read_text(encoding="utf-8")
        self.assertIn("export function criarCenarios", cenarios)
        self.assertIn("await carregar()", cenarios)
        importacao = (RAIZ / "static" / "js" / "importacao.js").read_text(encoding="utf-8")
        self.assertIn("export function criarImportacao", importacao)
        self.assertIn("/api/importacao/previa", importacao)
        self.assertIn("/api/importacao/confirmar", importacao)
        self.assertIn("static/js/importacao.js", workflow)
        config_extra = (RAIZ / "static" / "js" / "configuracoes-extra.js").read_text(encoding="utf-8")
        seguranca = (RAIZ / "static" / "js" / "seguranca-conta.js").read_text(encoding="utf-8")
        self.assertIn("export function criarConfiguracoesExtra", config_extra)
        self.assertIn("export function criarSegurancaConta", seguranca)
        self.assertNotIn("N.ui.", seguranca)
        self.assertNotIn("N.irPara(", seguranca)
        self.assertIn("async function carregarBackups()", config_extra)
        self.assertIn("static/js/configuracoes-extra.js", workflow)
        self.assertIn("static/js/seguranca-conta.js", workflow)
        arquitetura = (RAIZ / "static" / "js" / "arquitetura.js").read_text(encoding="utf-8")
        self.assertIn("export function criarArquitetura", arquitetura)
        self.assertIn("static/js/arquitetura.js", workflow)
        self.assertIn("export function criarRede", self.rede)
        self.assertIn("static/js/rede.js", workflow)

    def test_simulador_e_animacao_estao_integrados(self):
        simulador = (RAIZ / "static" / "js" / "simulador.js").read_text(encoding="utf-8")
        animacao = (RAIZ / "static" / "js" / "rede-animacao.js").read_text(encoding="utf-8")
        sessao = (RAIZ / "static" / "js" / "session.js").read_text(encoding="utf-8")
        for seletor in (
            'id="page-simulador"', 'id="simForm"', 'id="simDe"', 'id="simPara"',
            'id="simValor"', 'id="simData"', 'id="simHora"', 'id="simTipo"',
            'id="simPrevia"', 'id="simEnviar"', 'id="simImpacto"', 'id="simLista"',
            'id="simRestaurar"',
        ):
            self.assertIn(seletor, self.html)
        self.assertIn("simulador.init()", self.app)
        self.assertIn("simulador.render()", self.app)
        self.assertIn('/api/transacoes/validar', simulador)
        self.assertIn('/api/transacoes', simulador)
        self.assertIn('button[data-tab="padroes"]', animacao)
        self.assertIn("cy.resize()", animacao)
        self.assertIn("cy.fit(undefined,55)", animacao)
        self.assertIn('ligarZoom("zIn","aproximar")', self.rede)
        self.assertIn('ligarZoom("zOut","afastar")', self.rede)
        self.assertIn('ligarZoom("zFit","ajustar")', self.rede)
        self.assertIn('simulador:"simular"', sessao)

    def test_versao_e_integridade_do_vendor(self):
        conteudo = self.vendor.read_bytes()
        self.assertIn(b'Gh.version="3.34.4"', conteudo)
        esperado = self.checksum.read_text(encoding="utf-8").split()[0]
        obtido = hashlib.sha256(conteudo).hexdigest()
        self.assertEqual(obtido, esperado)


if __name__ == "__main__":
    unittest.main()
