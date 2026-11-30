"""Testes rápidos do protótipo: executar com python testar.py."""
import math
import networkx as nx
import numpy as np
from main import (carregar_dados, construir_grafos, calcular_matrizes,
                  gerar_resultados)

contas, transacoes = carregar_dados()
assert len(contas) == 40, "A base deveria ter 40 contas"
assert len(transacoes) == 160, "A base deveria ter 160 transações"
assert len({t['id'] for t in transacoes}) == 160, "IDs de transação duplicados"

grafo, sim = construir_grafos(contas, transacoes)
assert grafo.number_of_nodes() == 40
assert sum(a['quantidade'] for _,_,a in grafo.edges(data=True)) == 160
assert sum(a['centavos'] for _,_,a in grafo.edges(data=True)) == sum(t['centavos'] for t in transacoes)

ids = [c['id_conta'] for c in contas]
matrizes = calcular_matrizes(grafo, sim, ids)
assert matrizes['A'].shape == (40,40)
assert np.array_equal(matrizes['L'], matrizes['D'] - matrizes['A'])
assert np.array_equal(matrizes['L_simetrica'], matrizes['L_simetrica'].T)
assert np.allclose(matrizes['L_simetrica'].sum(axis=1), 0)

resultado = gerar_resultados()
assert len(resultado['contas']) == 40
assert len(resultado['transacoes']) == 160
assert sum(len(c['contas']) for c in resultado['comunidades']) == 40
assert all(0 <= c['score'] <= 100 for c in resultado['contas'])
assert len(resultado['espectral']['autovalores']) == 40
assert all(math.isfinite(v) for v in resultado['espectral']['autovalores'])
assert sum(v < 1e-8 for v in resultado['espectral']['autovalores']) == nx.number_connected_components(sim)

c025 = next(c for c in resultado['contas'] if c['id'] == 'C025')
assert (c025['inDeg'], c025['outDeg']) == (4, 6)
assert (c025['qtd_transacoes_entrada'], c025['qtd_transacoes_saida']) == (5, 7)
assert (c025['entrada'], c025['saida'], c025['flow']) == (20805.55, 78140.50, 98946.05)
assert abs(c025['imbalance'] - 0.57945668) < 1e-6

print('TESTES OK: dados, grafos, matrizes, Louvain, espectral, score e C025.')

# ---- Simulador web (app.py): API, período e transação simulada ----
import tempfile
from pathlib import Path
import os
os.environ['NEXO_BANCO'] = 'local'   # testes usam CSV + SQLite temporário
import db
db.SQLITE = Path(tempfile.mkdtemp()) / 'teste.db'   # não toca em dados/nexo.db
import auth
from banco.migracoes import migrar
from banco import repositorio
auth.iniciar_banco()
assert migrar() == 9 and migrar() == 9
import app as simulador
auth.cadastrar('52998224725', 'Analista Teste', 'analista@nexo.test', 'Senha123', 'Senha123', cargo='analista')
cliente = simulador.app.test_client()
H = {'X-Requested-With': 'NEXO'}
repositorio.adicionar_transacao_simulada(999, {
    "id_transacao": "S0001", "conta_origem": "C001", "conta_destino": "C002",
    "valor": "12.50", "data": "2026-11-02", "hora": "10:30", "tipo_transacao": "PIX"
})
assert repositorio.listar_transacoes_simuladas(999)[0]["id_transacao"] == "S0001"
assert repositorio.remover_transacao_simulada(999, "S0001")
cenario_id = repositorio.salvar_cenario(999, "Teste", {"valor": 42})
assert repositorio.buscar_cenario(999, cenario_id)["payload"]["valor"] == 42
assert repositorio.excluir_cenario(999, cenario_id)
repositorio.registrar_caso("C001", "em_verificacao", "Revisar fluxo da conta", "Analista")
assert repositorio.historico_caso("C001")[0]["situacao"] == "em_verificacao"
repositorio.salvar_cache("a" * 64, {"resultado": "ok"})
assert repositorio.obter_cache("a" * 64)["resultado"] == "ok"
assert cliente.post('/auth/entrar', headers=H, json={'documento': '52998224725', 'senha': 'Senha123'}).status_code == 200
base = cliente.get('/api/resultados').get_json()
assert base['dashboard']['total_transacoes'] == 160
assert 'matrizes' not in base  # matrizes n×n são carregadas sob demanda
assert len(base['risco']['contas']) == 40
assert 'instituicoes' in base['bancario'] and base['base']['contas'] == 40
assert cliente.get('/api/matrizes').get_json()['matrizes']['L_simetrica']
for formato in ("pdf", "xlsx", "csv", "docx", "pptx", "json"):
    exportado = cliente.get(f"/api/relatorio?tipo=analise&formato={formato}")
    assert exportado.status_code == 200 and len(exportado.data) > 100, formato
for formato in ("pdf", "xlsx", "csv", "docx", "pptx", "json"):
    exportado = cliente.get(f"/api/relatorio?tipo=comparacao&formato={formato}&a=base&b=atual")
    assert exportado.status_code == 200 and len(exportado.data) > 100, ("comparacao", formato)
risco = cliente.get('/api/risco').get_json()
assert len(risco['contas']) == 40 and 'evidencias' in risco['contas'][0]
parametros = cliente.get('/api/parametros-risco').get_json()
assert 'volume_min' in parametros['parametros']
assert cliente.post('/api/parametros-risco', headers=H, json={'volume_min': 20000}).status_code == 200
assert cliente.get('/api/parametros-risco').get_json()['parametros']['volume_min'] == 20000
assert cliente.get('/api/modalidades').status_code == 200
assert cliente.post('/api/casos/C001', headers=H, json={'situacao': 'em_verificacao', 'comentario': 'Verificar concentração de fluxo.'}).status_code == 201
assert cliente.get('/api/casos/C001').get_json()['historico'][0]['situacao'] == 'em_verificacao'
assert len(cliente.get('/api/casos').get_json()['casos']) == 1
assert cliente.post('/api/casos/C002', headers=H, json={'situacao': 'pendente', 'comentario': 'não'}).status_code == 400
assert cliente.put('/api/preferencias', headers=H, json={'preferencias': {'tema': 'escuro', 'compacto': True}}).status_code == 200
assert cliente.get('/api/preferencias').get_json()['preferencias']['tema'] == 'escuro'
assert cliente.post('/api/modalidades/ted_dia_util', headers=H, json={'acao': 'alertar'}).status_code == 403
assert cliente.get('/api/resultados?dias=7').get_json()['dashboard']['total_transacoes'] < 160
r = cliente.post('/api/transacoes', headers=H, json={'de': 'C001', 'para': 'C030', 'valor': '1000',
                                          'data': '2026-09-15', 'hora': '10:30', 'tipo': 'PIX'})
assert r.status_code == 201 and r.get_json()['impacto']
assert 'validacao_bancaria' in r.get_json()
bloqueada = cliente.post('/api/transacoes', headers=H, json={'de': 'C001', 'para': 'C030', 'valor': '100',
                                                   'data': '2026-09-19', 'hora': '12:00', 'tipo': 'TED'})
assert bloqueada.status_code == 400 and 'validacao_bancaria' in bloqueada.get_json()
assert cliente.get('/api/resultados').get_json()['dashboard']['total_transacoes'] == 161
comparacao = cliente.get('/api/comparar?a=base&b=atual').get_json()
assert comparacao['comparacao']['delta_transacoes'] == 1
salvo = cliente.post('/api/cenarios', headers=H, json={'nome': 'Cenário de teste'})
assert salvo.status_code == 201
cenario_id = salvo.get_json()['id']
comparacao_salva = cliente.get(f'/api/comparar?a=base&b={cenario_id}').get_json()
assert comparacao_salva['comparacao']['delta_transacoes'] == 1
assert cliente.get(f'/api/cenarios/{cenario_id}').get_json()['payload']['resultado']['dashboard']['total_transacoes'] == 161
assert len(cliente.get('/api/cenarios').get_json()['cenarios']) == 1
auth.cadastrar('11144477735', 'Outro Usuário', 'outro@nexo.test', 'Senha123', 'Senha123')
outro = simulador.app.test_client()
assert outro.post('/auth/entrar', headers=H, json={'documento': '11144477735', 'senha': 'Senha123'}).status_code == 200
assert outro.get('/api/resultados').get_json()['dashboard']['total_transacoes'] == 160
assert outro.get('/api/cenarios').get_json()['cenarios'] == []
assert outro.get('/api/preferencias').status_code == 403
assert outro.get('/api/casos').status_code == 200
assert outro.get('/api/risco').status_code == 200
assert outro.post('/api/casos/C001', headers=H, json={'situacao':'em_verificacao','comentario':'Sem permissão para editar'}).status_code == 403
assert cliente.post(f'/api/cenarios/{cenario_id}/restaurar', headers=H).status_code == 200
assert cliente.get('/api/resultados').get_json()['dashboard']['total_transacoes'] == 161
assert cliente.delete(f'/api/cenarios/{cenario_id}', headers=H).status_code == 200
assert cliente.post('/api/transacoes', headers=H, json={'de': 'C001', 'para': 'C001', 'valor': '5',
                                             'data': '2026-09-15', 'hora': '10:00'}).status_code == 400
assert cliente.post('/api/transacoes', headers=H, json={'de': 'C001', 'para': 'X999', 'valor': '5',
                                             'data': '2026-09-15', 'hora': '10:00'}).status_code == 400
assert cliente.delete('/api/transacoes/T0001', headers=H).status_code == 404  # base original é protegida
cliente.post('/api/simulacao/restaurar', headers=H)
assert cliente.get('/api/resultados').get_json()['dashboard']['total_transacoes'] == 160
print('TESTES OK: simulador web (API, período, simulação, validação e restauração).')
