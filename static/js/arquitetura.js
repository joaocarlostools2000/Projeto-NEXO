/* NEXO — visão da arquitetura e etapas do processamento. */
export function criarArquitetura({el}) {
  const $ = el;

  const camadas = [
    ["Excel → CSV → MySQL (Aiven)","Planilha exportada para CSV (exportar_excel.py) e carregada no MySQL do Aiven (migrar_mysql.py), com SSL."],
    ["Python — leitura e validação","main.carregar_dados() lê as tabelas contas/transacoes do MySQL (ou os CSVs no modo local) e valida IDs, contas, valores, datas e horas."],
    ["NumPy + NetworkX","Grafo dirigido, matrizes A, W, D, L, centralidades e Louvain."],
    ["Análise matemática","Laplaciana simétrica, autovalores/autovetores, score min-max e padrões."],
    ["API Flask (app.py)","/api/resultados, /api/transacoes (simulação), /api/exportar."],
    ["Interface web","Esta tela: consome o JSON da API e desenha grafos, matrizes e dashboards."]
  ];
  const ferramentas = [
    ["MySQL no Aiven","Tabelas contas, transacoes, usuarios, tokens_recuperacao e auditoria (db.py)."],
    ["Power BI","Pode consumir o JSON exportado em Relatórios."],
    ["GitHub","Versionamento do código e das entregas."]
  ];
  const passos = ["Validação dos dados","Grafo dirigido agregado","Matrizes A, W, D, L","Degree, flow e imbalance",
    "Betweenness e closeness","Louvain (comunidades)","Análise espectral","Score e ranking","Padrões estruturais","API e visualização"];
  function init(){
    el("archFlow").innerHTML = camadas.map(([n,d],i)=>
      `<div class="flow-box"><strong>${n}</strong><span>${d}</span></div>${i<camadas.length-1?'<div class="flow-arrow"></div>':""}`).join("");
    el("archTools").innerHTML = ferramentas.map(([n,d])=>
      `<div class="switch" style="align-items:flex-start"><div><p>${n}</p><span>${d}</span></div></div>`).join("");
    el("archSteps").innerHTML = passos.map(p=>`<li>${p}</li>`).join("");
  }
  return {init};

}
