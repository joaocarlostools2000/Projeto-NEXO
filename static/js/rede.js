/* NEXO — renderização e interação da rede de transações. */
export function criarRede({el, estado, ui, api, charts, fmtNum, fmtBRL, esc, pill, corCom}) {

  let grafo=null, carregandoGrafo=null, ligado=false, grafoComunidade=null, comunidadeAtual=null;
  let corPor="status", focoCom="", paleta="padrao", mostrarRotulos=true;

  function legenda(){
    const acessivel=paleta==="daltonismo";
    if(corPor==="com"){
      el("legenda").innerHTML=estado.dados.comunidades.map(c=>'<span><i style="background:'+corCom(c.id)+'"></i>Comunidade '+c.id+'</span>').join("");
    }else if(corPor==="risco"){
      el("legenda").innerHTML=acessivel
        ? '<span><i style="background:#D55E00"></i>Risco alto</span><span><i style="background:#E69F00"></i>Risco moderado</span><span><i style="background:#0072B2"></i>Risco baixo</span><span><i style="background:#009E73"></i>Sem indícios nas regras</span>'
        : '<span><i style="background:#C2263C"></i>Risco alto</span><span><i style="background:#D99311"></i>Risco moderado</span><span><i style="background:#0E8A9A"></i>Risco baixo</span><span><i style="background:#1E7A5A"></i>Sem indícios nas regras</span>';
    }else if(corPor==="papel"){
      el("legenda").innerHTML=acessivel
        ? '<span><i style="background:#0072B2"></i>Pessoa física</span><span><i style="background:#CC79A7"></i>Pessoa jurídica</span>'
        : '<span><i style="background:#1B5FA8"></i>Pessoa física</span><span><i style="background:#7B4FC4"></i>Pessoa jurídica</span>';
    }else{
      el("legenda").innerHTML=acessivel
        ? '<span><i style="background:#0072B2"></i>Normal</span><span><i style="background:#56B4E9"></i>Revisar</span><span><i style="background:#E69F00"></i>Em análise</span><span><i style="background:#D55E00"></i>Alta relevância</span><span><i style="background:#009E73"></i>Conexão simulada</span>'
        : '<span><i style="background:var(--blue)"></i>Normal / Revisar</span><span><i style="background:var(--amber)"></i>Em análise</span><span><i style="background:var(--red)"></i>Alta relevância estrutural</span><span><i style="background:var(--green)"></i>Conexão simulada</span>';
    }
  }
  function painel(id){
    const c=estado.porId[id];
    if(!c) return;
    const envia=estado.dados.transacoes.filter(t=>t.de===id), recebe=estado.dados.transacoes.filter(t=>t.para===id);
    const unicos=l=>[...new Set(l)].join(", ")||"—";
    ui.drawer('Conta '+c.id, `
      <div style="margin-bottom:14px">${pill(c.status)} <span style="font-size:12px;color:var(--ink-3)">${esc(c.titular)}</span></div>
      <p style="font-size:12.5px;color:var(--ink-2)">Instituição fictícia: <strong>${esc(estado.dados.bancario?.instituicoes?.[c.id]||"Não atribuída")}</strong><br>Data de abertura: <strong>${esc(c.data_abertura||"Não informada")}</strong></p>
      <div class="grid g2" style="gap:10px">
        ${[["Score",fmtNum(c.score,1)],["Ranking","#"+c.ranking],["Degree",c.degree],["Comunidade",c.com],["Betweenness",fmtNum(c.betw,3)],["Closeness",fmtNum(c.close,3)]]
          .map(([k,v])=>`<div class="kpi" style="padding:12px 14px;box-shadow:none"><h4>${k}</h4><div class="val" style="font-size:22px">${v}</div></div>`).join("")}
      </div>
      <p style="font-size:12.5px;color:var(--ink-2);margin:16px 0 4px"><strong>${c.inDeg}</strong> contas enviaram valores e <strong>${c.outDeg}</strong> contas receberam valores desta conta.</p>
      <p style="font-size:12.5px;color:var(--ink-2)">Entrada: <strong>${fmtBRL(c.entrada)}</strong> · Saída: <strong>${fmtBRL(c.saida)}</strong> · Imbalance ${fmtNum(c.imbalance,3)}</p>
      <p style="font-size:12.5px;color:var(--ink-2)">Recebe de: ${unicos(recebe.map(t=>t.de))}<br>Envia para: ${unicos(envia.map(t=>t.para))}</p>
      <button class="btn" style="width:100%;margin-top:12px" data-conta="${c.id}">Abrir detalhes da conta</button>
      <button class="btn ghost" style="width:100%;margin-top:8px" data-simular="${c.id}">Simular transação a partir desta conta</button>`);
  }

  function estatisticas(){
    const d=estado.dados,n=d.contas.length,m=d.rede.arestas.length;
    const top=[...d.contas].sort((a,b)=>b.betw-a.betw)[0];
    el("netStats").innerHTML=`
      <h3 style="margin:0 0 12px;font-size:14.5px">Resumo da rede</h3>
      <dl class="kv" style="grid-template-columns:190px 1fr;font-size:12.5px">
        <dt>Nós (contas)</dt><dd>${n}</dd><dt>Conexões dirigidas distintas</dt><dd>${m}</dd>
        <dt>Transações</dt><dd>${d.transacoes.length}</dd><dt>Densidade do grafo</dt><dd>${fmtNum(m/(n*(n-1)),3)}</dd>
        <dt>Maior intermediação</dt><dd><a href="#" data-conta="${top.id}" class="mono-id">${top.id}</a> · betweenness ${fmtNum(top.betw,3)}</dd>
        <dt>Comunidades (Louvain)</dt><dd>${d.dashboard.total_comunidades} · modularidade ${fmtNum(d.dashboard.modularidade_louvain,3)}</dd>
        <dt>Componentes conexas</dt><dd>${d.espectral.componentes_conexas}</dd>
      </dl>`;
  }

  async function garantirGrafo(){
    if(grafo) return grafo;
    if(carregandoGrafo) return carregandoGrafo;
    carregandoGrafo=(async()=>{
      const {criarGrafo}=await import("./grafo.js");
      grafo=await criarGrafo(el("graph"),{
        estado,
        aoSelecionar:id=>{
          const conta=estado.porId[id];
          el("grafoInfo").textContent=conta ? "Conta "+id+" · Comunidade "+conta.com+" · "+conta.status : "Seleção indisponível";
          painel(id);
        },
        aoSobrevoar:(c,event)=>{
          const tip=el("tip");
          if(!c||!event){tip.style.opacity=0;return;}
          tip.innerHTML=`<b>Conta ${esc(c.conta)}</b>
            <div>Score<span>${fmtNum(c.score,1)}</span></div>
            <div>Degree<span>${c.grau}</span></div>
            <div>Betweenness<span>${fmtNum(c.betw,3)}</span></div>
            <div>Closeness<span>${fmtNum(c.close,3)}</span></div>
            <div>Flow<span>${fmtBRL(c.flow)}</span></div>
            <div>Comunidade<span>${c.com}</span></div>
            <div>Status<span>${esc(c.status)}</span></div>`;
          tip.style.left=(event.clientX+14)+"px";tip.style.top=(event.clientY+14)+"px";tip.style.opacity=1;
        }
      });
      el("swLabels").onclick=()=>{
        mostrarRotulos=!mostrarRotulos;
        el("swLabels").classList.toggle("on",mostrarRotulos);
        el("swLabels").setAttribute("aria-pressed",String(mostrarRotulos));
        grafo.configurar({rotulos:mostrarRotulos});
      };
      el("corPor").onchange=async e=>{
        corPor=e.target.value;
        if(corPor==="risco" && !estado.dados.risco){
          try{
            const params=new URLSearchParams({dias:String(estado.periodo)});
            if(estado.filtroInicio)params.set("inicio",estado.filtroInicio);
            if(estado.filtroFim)params.set("fim",estado.filtroFim);
            estado.dados.risco=await api("/api/risco?"+params.toString());
          }catch(erro){ui.toast("Não foi possível carregar os indicadores de risco: "+esc(erro.message),true);return;}
        }
        grafo.configurar({corPor});legenda();
      };
      el("focoCom").onchange=e=>{focoCom=e.target.value;grafo.configurar({focoCom});};
      el("paleta").onchange=e=>{
        paleta=e.target.value;
        grafo.configurar({paleta});
        legenda();
        window.dispatchEvent(new CustomEvent("nexo:paleta-alterada",{detail:paleta}));
      };
      el("buscaConta")?.addEventListener("keydown",e=>{
        if(e.key==="Enter"){const id=e.currentTarget.value.trim().toUpperCase();if(estado.porId[id])grafo.focar(id);else ui.toast("Conta não encontrada na rede.",true);}
      });
      carregandoGrafo=null;
      return grafo;
    })().catch(erro=>{carregandoGrafo=null;ui.toast("Não foi possível carregar o grafo: "+esc(erro.message),true);throw erro;});
    return carregandoGrafo;
  }

  function interacoes(){
    if(ligado)return;
    // Os controles são ligados independentemente da criação do grafo.
    // Assim, um clique rápido também aguarda a instância ficar pronta.
    const ligarZoom=(id,metodo)=>{
      const botao=el(id);
      if(!botao||botao.dataset.nexoZoomLigado==="1")return;
      botao.dataset.nexoZoomLigado="1";
      botao.addEventListener("click",async evento=>{
        evento.preventDefault();
        evento.stopPropagation();
        try{
          const instancia=await garantirGrafo();
          await new Promise(resolve=>requestAnimationFrame(resolve));
          instancia.cy.resize();
          instancia[metodo]();
        }catch(erro){
          ui.toast("Não foi possível ajustar a visualização: "+esc(erro.message),true);
        }
      });
    };
    ligarZoom("zIn","aproximar");
    ligarZoom("zOut","afastar");
    ligarZoom("zFit","ajustar");
    el("redeTabs").addEventListener("click",async e=>{
      const b=e.target.closest("button[data-tab]");if(!b)return;
      [...el("redeTabs").children].forEach(x=>x.classList.toggle("active",x===b));
      ["grafo","padroes","comunidades","matriz"].forEach(t=>el("tab-"+t).style.display=t===b.dataset.tab?"":"none");
      if(b.dataset.tab==="matriz")matrizes();
      if(b.dataset.tab==="comunidades")await abrirGrafoComunidade();
      if(b.dataset.tab==="grafo"&&grafo){grafo.cy.resize();grafo.ajustar();}
    });
    el("matSel").addEventListener("change",matrizes);
    el("comunidadesGrid").addEventListener("click", async e=>{
      const botao=e.target.closest("button[data-comunidade]");
      if(!botao)return;
      focoCom=String(botao.dataset.comunidade);
      previewComunidade(focoCom);
      corPor="com";
      el("focoCom").value=focoCom;
      el("corPor").value="com";
      await garantirGrafo();
      grafo.configurar({corPor,focoCom,paleta,rotulos:mostrarRotulos});
      legenda();
      const aba=el("redeTabs").querySelector('button[data-tab="grafo"]');
      aba.click();
      grafo.ajustar();
    });
    ligado=true;
  }

  /* ---- padrões, comunidades e matrizes ---- */
  function mini(tipo){
    const s = (pts, ligs) => `<svg viewBox="0 0 170 74" style="width:100%;max-width:200px;height:auto">
      ${ligs.map(([a,b])=>`<line x1="${pts[a][0]}" y1="${pts[a][1]}" x2="${pts[b][0]}" y2="${pts[b][1]}" stroke="var(--ink-3)" stroke-width="1.4" marker-end="url(#setaMini)"/>`).join("")}
      ${pts.map(p=>`<circle cx="${p[0]}" cy="${p[1]}" r="${p[2]||7}" fill="${p[3]||"var(--blue)"}"/>`).join("")}</svg>`;
    return {
      "Fan-in": s([[20,12],[20,37],[20,62],[130,37,11,"var(--amber)"]], [[0,3],[1,3],[2,3]]),
      "Fan-out": s([[30,37,11,"var(--amber)"],[140,12],[140,37],[140,62]], [[0,1],[0,2],[0,3]]),
      "Cadeia de repasse": s([[16,37],[62,37],[108,37],[152,37]], [[0,1],[1,2],[2,3]]),
      "Hub": s([[85,37,13,"var(--red)"],[18,12],[18,62],[152,12],[152,62],[85,6,6],[85,68,6]], [[1,0],[2,0],[0,3],[0,4],[5,0],[0,6]]),
      "Ponte": s([[18,20],[18,54],[85,37,11,"var(--amber)"],[152,20],[152,54]], [[0,2],[1,2],[2,3],[2,4]])
    }[tipo];
  }

  function padroes(){
    const desc = {
      "Fan-in":"Muitas contas distintas enviando para uma única conta.",
      "Fan-out":"Uma conta distribuindo valores para várias contas distintas.",
      "Cadeia de repasse":"O valor passa por contas em sequência: conta → conta → conta → conta.",
      "Hub":"Conta com grande número de conexões de entrada e saída.",
      "Ponte":"Conta com alta intermediação entre partes distintas da rede."
    };
    const link = id => `<a href="#" data-conta="${id}" class="mono-id">${id}</a>`;
    const texto = p => p.tipo==="Fan-in" ? `${p.exemplo.join(", ")} → ${link(p.conta)}`
      : p.tipo==="Fan-out" ? `${link(p.conta)} → ${p.exemplo.join(", ")}`
      : p.tipo==="Cadeia de repasse" ? p.exemplo.map(link).join(" → ")
      : p.tipo==="Hub" ? `${link(p.conta)} · degree ${p.exemplo}`
      : `${link(p.conta)} · betweenness ${fmtNum(p.exemplo,3)}`;
    el("padroesGrid").innerHTML = `<svg width="0" height="0" style="position:absolute"><defs><marker id="setaMini" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 Z" fill="var(--ink-3)"/></marker></defs></svg>` +
      Object.keys(desc).map(tipo=>{
        const casos = estado.dados.padroes.filter(p=>p.tipo===tipo);
        return `<div class="pattern"><h4>${tipo} <span class="chip" style="margin-left:6px">${casos.length} ocorrência(s)</span></h4><p>${desc[tipo]}</p>
          ${mini(tipo)}
          <div style="font-size:12px;color:var(--ink-2);margin-top:10px;line-height:1.9">${casos.slice(0,4).map(texto).join("<br>") || "Nenhum caso no período."}
          ${casos.length>4?`<br><span style="color:var(--ink-3)">+ ${casos.length-4} outros</span>`:""}
          ${tipo==="Cadeia de repasse"?'<ul class="pattern-actions"><li><button class="btn ghost sm" type="button" data-animar="repasse">Ver animação da cadeia</button></li></ul>':""}</div>
          <div class="chip-row" style="margin-top:10px"><span class="chip">Critério: ${esc(casos[0]?.criterio || "—")}</span></div></div>`;
      }).join("");
  }

  function previewComunidade(id){
    const grupo=estado.dados.comunidades.find(c=>String(c.id)===String(id));
    grafoComunidade?.destruir();grafoComunidade=null;el("grafoCom").cy=null;
    if(!grupo){comunidadeAtual=null;el("grafoCom").innerHTML='<p class="empty">Selecione uma comunidade para visualizar suas conexões.</p>';return;}
    comunidadeAtual=String(grupo.id);
    el("grafoCom").innerHTML='<div id="grafoComCanvas" class="compare-graph" role="img" aria-label="Grafo da comunidade '+esc(grupo.id)+'"></div><p class="period">'+grupo.quantidade_contas+' contas · rede interna da comunidade selecionada</p>';
  }

  async function abrirGrafoComunidade(){
    if(!comunidadeAtual)return;
    grafoComunidade?.destruir();grafoComunidade=null;
    const grupo=estado.dados.comunidades.find(c=>String(c.id)===comunidadeAtual);
    if(!grupo)return;
    const ids=new Set(grupo.contas);
    const dados={
      ...estado.dados,
      contas:estado.dados.contas.filter(c=>ids.has(c.id)),
      transacoes:estado.dados.transacoes.filter(t=>ids.has(t.de)&&ids.has(t.para)),
      rede:{...estado.dados.rede,arestas:estado.dados.rede.arestas.filter(a=>ids.has(a.de)&&ids.has(a.para))},
      comunidades:[grupo]
    };
    const estadoMini={dados,porId:Object.fromEntries(dados.contas.map(c=>[c.id,c]))};
    const {criarGrafo}=await import("./grafo.js");
    grafoComunidade=await criarGrafo(el("grafoComCanvas"),{estado:estadoMini,aoSelecionar:id=>painel(id)});
    grafoComunidade.configurar({paleta});
    grafoComunidade.atualizar();
    await new Promise(resolve=>requestAnimationFrame(resolve));
    grafoComunidade.cy.resize();grafoComunidade.ajustar();
    el("grafoCom").cy=grafoComunidade.cy;
  }

  function comunidades(){
    const d = estado.dados;
    el("comNota").innerHTML = `Comunidades obtidas pelo <strong>algoritmo de Louvain</strong> (NetworkX, grafo não direcionado, peso = número de transferências, semente 42). Modularidade: <strong>${fmtNum(d.dashboard.modularidade_louvain,3)}</strong>. O resultado pode diferir das comunidades planejadas na planilha.`;
    el("comunidadesGrid").innerHTML = d.comunidades.map(g=>`
      <div class="card" style="border-top:3px solid ${corCom(g.id)}"><div class="card-head"><div><h3>Comunidade ${g.id}</h3><p>${g.contas.join(" · ")}</p></div><button class="btn ghost sm" type="button" data-comunidade="${g.id}" data-grafo-com="${g.id}">Abrir comunidade</button></div>
        <div class="card-body"><dl class="kv" style="grid-template-columns:160px 1fr;font-size:12.5px">
          <dt>Contas</dt><dd>${g.quantidade_contas}</dd>
          <dt>Transações incidentes</dt><dd>${g.quantidade_transacoes_incidentes} (${g.quantidade_transacoes_internas} internas)</dd>
          <dt>Volume incidente</dt><dd>${fmtBRL(g.volume_incidente)}</dd>
          <dt>Volume interno</dt><dd>${fmtBRL(g.volume_interno)}</dd>
          <dt>Conta mais conectada</dt><dd><a href="#" data-conta="${g.conta_mais_conectada}" class="mono-id">${g.conta_mais_conectada}</a> (degree ${estado.porId[g.conta_mais_conectada].degree})</dd>
        </dl></div></div>`).join("");
    const atual = el("focoCom").value;
    el("focoCom").innerHTML = `<option value="">Nenhuma</option>` + d.comunidades.map(c=>`<option value="${c.id}">Comunidade ${c.id}</option>`).join("");
    el("focoCom").value = d.comunidades.some(c=>String(c.id)===atual) ? atual : "";
    focoCom = el("focoCom").value;
    previewComunidade(d.comunidades[0]?.id);
  }

  const descMatriz = {
    A:"Adjacência dirigida: 1 em (i, j) indica que a conta da linha transferiu para a da coluna.",
    W:"Pesos: soma em R$ transferida da linha para a coluna (valores em milhares).",
    D:"Grau de saída de cada conta na diagonal.",
    L:"Laplaciana dirigida L = D − A (não simétrica).",
    A_simetrica:"Adjacência sem direção: base da análise espectral.",
    L_simetrica:"Laplaciana simétrica Ls = Ds − As, usada em L v = λ v."
  };

  async function matrizes(){
    if(!estado.matrizes){
      try{
        const params=new URLSearchParams({dias:String(estado.periodo)});
        if(estado.filtroInicio)params.set("inicio",estado.filtroInicio);
        if(estado.filtroFim)params.set("fim",estado.filtroFim);
        const resposta = await api("/api/matrizes?"+params.toString());
        estado.matrizes = resposta.matrizes;
        estado.espectral = resposta.espectral;
      }catch(erro){ ui.toast(esc(erro.message), true); return; }
    }
    const nome = el("matSel").value, m = estado.matrizes, ids = m.ordem_contas, M = m[nome];
    el("matTitulo").textContent = `Matriz ${nome.replace("_simetrica"," simétrica")} — ${ids.length} × ${ids.length}`;
    el("matDesc").textContent = descMatriz[nome];
    const maxW = Math.max(...M.flat().map(Math.abs), 1);
    const celula = (v,i,j) => {
      if(!v) return `<td style="color:var(--ink-3);opacity:.35">0</td>`;
      if(i===j) return `<td class="diagd" title="${ids[i]}">${v}</td>`;
      if(nome==="W"){
        const a = (0.15 + 0.85*v/maxW).toFixed(2);
        return `<td style="background:rgba(27,95,168,${a});color:${a>0.55?"#fff":"var(--ink)"}" title="${ids[i]} → ${ids[j]}: ${fmtBRL(v)}">${(v/1000).toFixed(1)}</td>`;
      }
      return `<td class="one" title="${ids[i]} → ${ids[j]}">${v}</td>`;
    };
    el("matFull").innerHTML = `<table class="matrix heat"><thead><tr><th></th>${ids.map(i=>`<th>${i.slice(1)}</th>`).join("")}</tr></thead><tbody>
      ${M.map((linha,i)=>`<tr><th>${ids[i]}</th>${linha.map((v,j)=>celula(v,i,j)).join("")}</tr>`).join("")}</tbody></table>`;

    const e = estado.espectral, av = e.autovalores;
    charts.barras(el("chartEig"), av.map((v,i)=>({rotulo:`λ${i+1}`, valor:v, cor: v<1e-8?"var(--amber)":"var(--blue)"})),
      v=>fmtNum(v,4), v=>fmtNum(v,1));
    const zeros = av.filter(v=>v<1e-8).length;
    el("espectralInfo").innerHTML = `<dl class="kv" style="grid-template-columns:200px 1fr;font-size:12.5px">
        <dt>Matriz utilizada</dt><dd>${esc(e.matriz_utilizada)}</dd>
        <dt>Equação</dt><dd>${esc(e.equacao)}</dd>
        <dt>Autovalores iguais a zero</dt><dd>${zeros}</dd>
        <dt>Componentes conexas</dt><dd>${e.componentes_conexas} ${zeros===e.componentes_conexas?"✔ confere":"✖ diverge"}</dd>
        <dt>λ₂ (conectividade algébrica)</dt><dd>${fmtNum(e.segundo_menor_autovalor,6)}</dd>
        <dt>Maior autovalor</dt><dd>${fmtNum(av[av.length-1],4)}</dd>
      </dl>
      <p style="font-size:12.5px;color:var(--ink-2);margin:14px 0 0">O número de autovalores nulos da Laplaciana é igual ao número de componentes conexas. λ₂ = 0 indica rede desconexa; isso descreve a estrutura, não risco.</p>
      <p style="font-size:12px;color:var(--ink-3)">${esc(e.observacao)}</p>`;
  }

  function init(){
    interacoes();
    window.addEventListener("nexo:paleta",e=>{
      paleta=e.detail==="daltonismo"?"daltonismo":"padrao";
      if(el("paleta"))el("paleta").value=paleta;
      if(grafo)grafo.configurar({paleta});
      if(grafoComunidade)grafoComunidade.configurar({paleta});
      legenda();
    });
  }
  function atualizar(){
    if(!ligado) init();
    legenda();estatisticas();padroes();comunidades();
    if(grafo){grafo.configurar({corPor,focoCom,paleta,rotulos:mostrarRotulos});grafo.atualizar();}
    if(el("redeTabs").querySelector("button[data-tab='matriz'].active"))matrizes();
  }
  async function abrir(){
    interacoes();
    await garantirGrafo();
    if(!estado.dados)return;
    grafo.configurar({corPor,focoCom,paleta,rotulos:mostrarRotulos});
    // A página já está ativa; aguarda o layout do navegador para medir o container
    // com dimensões reais antes de calcular o layout e o enquadramento.
    await new Promise(resolve => requestAnimationFrame(resolve));
    grafo.cy.resize();
    grafo.atualizar();
    await new Promise(resolve => requestAnimationFrame(resolve));
    grafo.ajustar();
  }
  function redesenhar(){
    if(!grafo)return;
    grafo.configurar({corPor,focoCom,paleta,rotulos:mostrarRotulos});
    grafo.cy.resize();
    grafo.ajustar();
  }
  function rotulos(v){mostrarRotulos=!!v;if(grafo)grafo.configurar({rotulos:mostrarRotulos});}
  function limparFoco(){focoCom="";if(el("focoCom"))el("focoCom").value="";if(grafo)grafo.configurar({focoCom:""});}
  return {atualizar,abrir,redesenhar,rotulos,limparFoco};


}
