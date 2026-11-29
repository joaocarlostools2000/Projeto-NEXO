/* =========================================================
   NEXO — simulador web
   Camadas: api → estado → charts → views → router
   Todas as métricas vêm do backend Python (app.py → main.py).
   ========================================================= */
const NEXO = (() => {
"use strict";

/* ---------------------------------------------------------
   1. UTILIDADES
   --------------------------------------------------------- */
const el = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const fmtBRL = v => (+v).toLocaleString("pt-BR",{style:"currency",currency:"BRL"});
const fmtNum = (v,d=2) => (+v).toLocaleString("pt-BR",{minimumFractionDigits:d,maximumFractionDigits:d});
const fmtData = iso => iso ? iso.split("-").reverse().join("/") : "—";
const paraData = iso => { const [a,m,d] = iso.split("-").map(Number); return new Date(a, m-1, d); };
const classeStatus = s => s==="Alta relevância" ? "alta" : s==="Em análise" ? "analise" : s==="Revisar" ? "revisar" : "normal";
const pill = s => `<span class="pill ${classeStatus(s)}">${esc(s)}</span>`;
const corStatus = s => s==="Alta relevância" ? "var(--red)" : s==="Em análise" ? "var(--amber)" : "var(--blue)";
const CORES_COM = ["#1B5FA8","#D99311","#1E7A5A","#C2263C","#7B4FC4","#0E8A9A","#B5578A","#6B7D1E","#8A5A2B","#4A5A6E","#2F9E44","#E8590C"];
const corCom = n => CORES_COM[(n-1) % CORES_COM.length];

const ui = {
  modal(titulo, html){ el("modalTitle").textContent = titulo; el("modalBody").innerHTML = html; el("overlay").classList.add("open"); },
  closeModal(){ el("overlay").classList.remove("open"); },
  drawer(titulo, html){ el("drawerTitle").textContent = titulo; el("drawerBody").innerHTML = html; el("drawer").classList.add("open"); },
  closeDrawer(){ el("drawer").classList.remove("open"); },
  toast(msg, erro=false){
    const t = el("toast"); t.innerHTML = msg; t.classList.toggle("erro", erro); t.classList.add("on");
    clearTimeout(ui._t); ui._t = setTimeout(()=>t.classList.remove("on"), erro ? 5000 : 3800);
  }
};

/* ---------------------------------------------------------
   2. API E ESTADO
   --------------------------------------------------------- */
const estado = {
  usuario: null, cargos: {}, permissoes: {},
  periodo: 0, dados: null, porId: {}, matrizes: null, espectral: null, limiares: {analise:45, alta:70},
  destaque: new Set(), ultimoImpacto: null
};

async function api(url, opcoes={}){
  el("loading").classList.add("on");
  try{
    const r = await fetch(url, {headers:{"Content-Type":"application/json", "X-Requested-With":"NEXO"}, ...opcoes});
    if(r.status === 401){ location.href = "/login"; throw new Error("Sessão expirada."); }
    const corpo = await r.json().catch(()=>({}));
    if(!r.ok) throw new Error(corpo.erro || `Erro ${r.status} no servidor`);
    return corpo;
  } finally { el("loading").classList.remove("on"); }
}

/* ---- permissões do usuário logado (a API também verifica cada pedido) ---- */
const pode = permissao => !!estado.usuario?.permissoes.includes(permissao);
const PERMISSAO_PAGINA = {simulador:"simular", relatorios:"relatorios", config:"configurar",
                          usuarios:"gerenciar_usuarios", auditoria:"ver_auditoria",
                          risco:"investigar", historico:"simular", importacao:"importar_base"};
const iniciais = nome => nome.split(/\s+/).filter(Boolean).map(p=>p[0]).slice(0,2).join("").toUpperCase();

async function carregarUsuario(){
  const r = await api("/auth/eu");
  Object.assign(estado, {usuario:r.usuario, cargos:r.cargos, permissoes:r.permissoes});
  const u = r.usuario;
  el("userNome").textContent = u.nome;
  el("userCargo").textContent = `${u.cargo_nome} · ${u.documento}`;
  el("userAvatar").textContent = el("chipAvatar").textContent = iniciais(u.nome);
  el("chipCargo").textContent = u.cargo_nome;
  document.querySelectorAll("#nav button[data-page]").forEach(b => {
    const perm = PERMISSAO_PAGINA[b.dataset.page];
    b.hidden = perm ? !pode(perm) : false;
  });
  el("navAdmin").hidden = !pode("gerenciar_usuarios") && !pode("ver_auditoria");
  ["simular","exportar"].forEach(p => document.body.classList.toggle("sem-"+p, !pode(p)));
}

/* status das contas pelos limiares atuais; transações herdam a maior nota das duas contas */
function classificar(){
  const {analise, alta} = estado.limiares;
  estado.dados.contas.forEach(c => {
    c.status = c.score >= alta ? "Alta relevância" : c.score >= analise ? "Em análise"
             : c.score >= analise*0.66 ? "Revisar" : "Normal";
  });
  estado.dados.transacoes.forEach(t => {
    const nota = Math.max(estado.porId[t.de].score, estado.porId[t.para].score);
    t.status = nota >= alta ? "Alta relevância" : nota >= analise ? "Em análise" : "Normal";
  });
}

async function carregar(){
  const dados = await api(`/api/resultados?dias=${estado.periodo}`);
  estado.dados = dados;
  estado.matrizes = null;
  estado.espectral = dados.espectral;
  estado.porId = Object.fromEntries(dados.contas.map(c=>[c.id,c]));
  const ref = paraData(dados.simulacao.data_referencia);
  dados.transacoes.forEach(t => { t.dias = Math.round((ref - paraData(t.data))/86400000); });
  classificar();
  el("sysStatus").textContent = `Backend Python conectado · ${dados.simulacao.transacoes_simuladas} simulada(s)`;
  el("baseLabel").textContent = `referência ${fmtData(dados.simulacao.data_referencia)} · ${dados.dashboard.total_contas} contas`;
  renderTudo();
}

function renderTudo(){
  dashboard.render(); transacoes.init(); rede.atualizar(); contas.init();
  simulador.render(); config.render();
  if(document.querySelector("#page-conta.active") && detalheConta.atual) detalheConta.render(detalheConta.atual);
}

/* ---------------------------------------------------------
   3. GRÁFICOS EM SVG (sem dependências externas)
   --------------------------------------------------------- */
const charts = {
  area(alvo, pontos){
    if(pontos.length < 2){ alvo.innerHTML = `<div class="empty">Dados insuficientes no período.</div>`; return; }
    const W=760, H=250, P={t:14,r:14,b:26,l:54};
    const max = Math.max(...pontos.map(p=>p.valor),1)*1.1;
    const x = i => P.l + i*(W-P.l-P.r)/(pontos.length-1);
    const y = v => H-P.b - v/max*(H-P.t-P.b);
    const linha = pontos.map((p,i)=>`${i?"L":"M"}${x(i).toFixed(1)},${y(p.valor).toFixed(1)}`).join("");
    const area = `${linha}L${x(pontos.length-1)},${H-P.b}L${x(0)},${H-P.b}Z`;
    const ticks = [0,.25,.5,.75,1].map(f=>{
      const v = max*f, yy=y(v);
      return `<line x1="${P.l}" x2="${W-P.r}" y1="${yy}" y2="${yy}" stroke="var(--line)"/>
              <text x="${P.l-8}" y="${yy+4}" text-anchor="end" font-size="10" fill="var(--ink-3)">${(v/1000).toFixed(0)}k</text>`;
    }).join("");
    const passo = Math.ceil(pontos.length/7);
    const labels = pontos.map((p,i)=> i%passo===0 || i===pontos.length-1
      ? `<text x="${x(i)}" y="${H-8}" text-anchor="middle" font-size="10" fill="var(--ink-3)">${p.data.toLocaleDateString("pt-BR",{day:"2-digit",month:"2-digit"})}</text>` : "").join("");
    const marcas = pontos.map((p,i)=>`<circle cx="${x(i)}" cy="${y(p.valor)}" r="${p.valor?2.5:0}" fill="var(--blue)"/><circle cx="${x(i)}" cy="${y(p.valor)}" r="9" fill="transparent"><title>${p.data.toLocaleDateString("pt-BR")} · ${fmtBRL(p.valor)} · ${p.qtd} transação(ões)</title></circle>`).join("");
    alvo.innerHTML = `<svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto">
      <defs><linearGradient id="gA" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="var(--blue)" stop-opacity=".28"/><stop offset="100%" stop-color="var(--blue)" stop-opacity="0"/>
      </linearGradient></defs>
      ${ticks}<path d="${area}" fill="url(#gA)"/><path d="${linha}" fill="none" stroke="var(--blue)" stroke-width="2"/>${labels}${marcas}</svg>`;
  },

  rosca(alvo, fatias){
    const total = fatias.reduce((a,f)=>a+f.valor,0), R=74, r=48, cx=95, cy=95;
    if(!total){ alvo.innerHTML = `<div class="empty">Sem transações no período.</div>`; return; }
    let ang = -Math.PI/2, paths="";
    fatias.filter(f=>f.valor).forEach(f=>{
      // fatia de 100% vira círculo completo (arco SVG não fecha em 360°)
      const a2 = ang + Math.min(f.valor/total, 0.9999)*Math.PI*2, grande = (a2-ang)>Math.PI?1:0;
      const p = (raio,a)=>[cx+raio*Math.cos(a), cy+raio*Math.sin(a)];
      const [x1,y1]=p(R,ang),[x2,y2]=p(R,a2),[x3,y3]=p(r,a2),[x4,y4]=p(r,ang);
      paths += `<path d="M${x1},${y1}A${R},${R} 0 ${grande} 1 ${x2},${y2}L${x3},${y3}A${r},${r} 0 ${grande} 0 ${x4},${y4}Z" fill="${f.cor}"><title>${f.nome}: ${f.valor}</title></path>`;
      ang = a2;
    });
    alvo.innerHTML = `<div style="display:flex;align-items:center;gap:18px;flex-wrap:wrap">
      <svg viewBox="0 0 190 190" style="width:170px;height:170px;flex:0 0 170px">${paths}
        <text x="95" y="92" text-anchor="middle" font-size="24" font-weight="700" fill="var(--ink)">${total}</text>
        <text x="95" y="108" text-anchor="middle" font-size="10" fill="var(--ink-3)">transações</text></svg>
      <div style="font-size:12.5px;line-height:2.1">
        ${fatias.map(f=>`<div><i style="display:inline-block;width:10px;height:10px;border-radius:3px;background:${f.cor};margin-right:8px"></i>${f.nome} <b style="margin-left:6px">${f.valor}</b> <span style="color:var(--ink-3)">(${Math.round(f.valor/total*100)}%)</span></div>`).join("")}
      </div></div>`;
  },

  barras(alvo, itens, fmt=fmtBRL, eixo=v=>(v/1000).toFixed(0)+"k"){
    const W=620,H=200,P={t:12,r:10,b:30,l:52};
    const max = Math.max(...itens.map(i=>i.valor),1e-9)*1.15;
    const lg = (W-P.l-P.r)/itens.length;
    const mostra = Math.ceil(itens.length/14);
    const barras = itens.map((it,i)=>{
      const h = (it.valor/max)*(H-P.t-P.b), x=P.l+i*lg+lg*0.2, y=H-P.b-h;
      return `<rect x="${x}" y="${y}" width="${lg*0.6}" height="${Math.max(h,1)}" rx="2" fill="${it.cor||"var(--blue)"}" opacity=".85"><title>${esc(it.rotulo)}: ${fmt(it.valor)}</title></rect>
              ${i%mostra===0?`<text x="${x+lg*0.3}" y="${H-10}" text-anchor="middle" font-size="10" fill="var(--ink-3)">${esc(it.rotulo)}</text>`:""}`;
    }).join("");
    const base = [0,.5,1].map(f=>{const yy=H-P.b-f*(H-P.t-P.b);
      return `<line x1="${P.l}" x2="${W-P.r}" y1="${yy}" y2="${yy}" stroke="var(--line)"/><text x="${P.l-8}" y="${yy+4}" text-anchor="end" font-size="10" fill="var(--ink-3)">${eixo(max*f)}</text>`;}).join("");
    alvo.innerHTML = `<svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto">${base}${barras}</svg>`;
  }
};

/* ---------------------------------------------------------
   4. DASHBOARD
   --------------------------------------------------------- */
const dashboard = {
  render(){
    const d = estado.dados, tx = d.transacoes, sim = d.simulacao;
    const emAnalise = d.contas.filter(c=>c.status==="Em análise"||c.status==="Alta relevância").length;
    el("dashKpis").innerHTML = `
      <div class="kpi"><h4>Transações analisadas</h4><div class="val">${tx.length}</div><div class="sub">${fmtBRL(d.dashboard.volume_total)} · ${sim.transacoes_simuladas} simulada(s)</div></div>
      <div class="kpi"><h4>Contas analisadas</h4><div class="val">${d.dashboard.total_contas}</div><div class="sub">${d.dashboard.total_arestas_dirigidas_distintas} conexões dirigidas distintas</div></div>
      <div class="kpi warn"><h4>Contas em análise</h4><div class="val">${emAnalise}</div><div class="sub">score ≥ ${estado.limiares.analise} (limiar provisório)</div></div>
      <div class="kpi"><h4>Comunidades identificadas</h4><div class="val">${d.dashboard.total_comunidades}</div><div class="sub">Louvain · modularidade ${fmtNum(d.dashboard.modularidade_louvain,3)}</div></div>`;

    // série diária real a partir das transações do período
    const porDia = {};
    tx.forEach(t => { (porDia[t.data] ||= {valor:0,qtd:0}); porDia[t.data].valor += t.valor; porDia[t.data].qtd++; });
    const datas = Object.keys(porDia).sort();
    const serie = [];
    if(datas.length){
      const fim = paraData(sim.data_referencia);
      const ini = estado.periodo ? new Date(fim.getFullYear(), fim.getMonth(), fim.getDate()-estado.periodo+1) : paraData(datas[0]);
      for(let dt = new Date(ini); dt <= fim; dt.setDate(dt.getDate()+1)){
        const iso = `${dt.getFullYear()}-${String(dt.getMonth()+1).padStart(2,"0")}-${String(dt.getDate()).padStart(2,"0")}`;
        serie.push({data:new Date(dt), valor: porDia[iso]?.valor || 0, qtd: porDia[iso]?.qtd || 0});
      }
    }
    charts.area(el("chartVolume"), serie);
    charts.rosca(el("chartDist"), [
      {nome:"Normal", valor:tx.filter(t=>t.status==="Normal").length, cor:"var(--blue)"},
      {nome:"Em análise", valor:tx.filter(t=>t.status==="Em análise").length, cor:"var(--amber)"},
      {nome:"Alta relevância estrutural", valor:tx.filter(t=>t.status==="Alta relevância").length, cor:"var(--red)"}
    ]);
    el("dashTop").innerHTML = [...d.contas].sort((a,b)=>b.score-a.score).slice(0,8).map(c=>`
      <tr class="clickable" data-conta="${c.id}">
        <td class="mono-id">${c.id}</td><td class="num"><strong>${fmtNum(c.score,1)}</strong></td><td class="num">${c.degree}</td>
        <td class="num">${fmtNum(c.betw,3)}</td><td class="num">${fmtNum(c.close,3)}</td>
        <td class="num">${c.com}</td><td>${pill(c.status)}</td></tr>`).join("");
  }
};

/* ---------------------------------------------------------
   5. TRANSAÇÕES
   --------------------------------------------------------- */
const transacoes = (() => {
  const porPagina = 12;
  let pagina = 1, ligado = false;

  function filtrar(){
    const busca = el("txSearch").value.trim().toUpperCase();
    const conta = el("txConta").value, status = el("txStatus").value;
    const tipo = el("txTipo").value, min = parseFloat(el("txMin").value) || 0;
    return estado.dados.transacoes.filter(t =>
      (!busca || t.id.includes(busca) || t.de.includes(busca) || t.para.includes(busca)) &&
      (!conta || t.de===conta || t.para===conta) &&
      (!status || t.status===status) &&
      (!tipo || t.tipo===tipo) &&
      t.valor >= min
    ).sort((a,b)=> (b.data+b.hora).localeCompare(a.data+a.hora));
  }

  function render(){
    const lista = filtrar();
    const totalPag = Math.max(1, Math.ceil(lista.length/porPagina));
    if(pagina>totalPag) pagina = totalPag;
    const fatia = lista.slice((pagina-1)*porPagina, pagina*porPagina);

    el("txBody").innerHTML = fatia.length ? fatia.map(t=>`
      <tr class="clickable" data-tx="${t.id}">
        <td class="mono-id">${t.id} ${t.simulada?'<span class="chip sim">simulada</span>':""}</td><td>${fmtData(t.data)} ${t.hora}</td>
        <td>${t.de}</td><td>${t.para}</td><td class="num">${fmtBRL(t.valor)}</td>
        <td>${esc(t.tipo)}</td><td>${pill(t.status)}</td></tr>`).join("")
      : `<tr><td colspan="7" class="empty">Nenhuma transação atende a esses filtros. Ajuste a busca ou limpe os filtros.</td></tr>`;

    const btn = (rot,p,ativo,desab)=>`<button ${desab?"disabled":""} data-pg="${p}" class="${ativo?"active":""}">${rot}</button>`;
    let pg = `<span style="font-size:12px;color:var(--ink-3);margin-right:auto">${lista.length} transações no período</span>`;
    pg += btn("‹", pagina-1, false, pagina===1);
    for(let i=1;i<=totalPag;i++){
      if(i===1 || i===totalPag || Math.abs(i-pagina)<=2) pg += btn(i, i, i===pagina, false);
      else if(Math.abs(i-pagina)===3) pg += `<span style="color:var(--ink-3)">…</span>`;
    }
    pg += btn("›", pagina+1, false, pagina===totalPag);
    el("txPager").innerHTML = pg;
  }

  function detalhe(id){
    const t = estado.dados.transacoes.find(x=>x.id===id);
    const relacionadas = estado.dados.transacoes.filter(x=>x.id!==id && (x.de===t.de||x.para===t.de||x.de===t.para||x.para===t.para));
    ui.modal(`Transação ${t.id}`, `
      <dl class="kv">
        <dt>Identificador</dt><dd>${t.id} ${t.simulada?'<span class="chip sim">simulada</span>':""}</dd>
        <dt>Conta de origem</dt><dd><a href="#" data-conta="${t.de}" class="mono-id">${t.de}</a> · ${esc(estado.porId[t.de].titular)} · score ${fmtNum(estado.porId[t.de].score,1)}</dd>
        <dt>Conta de destino</dt><dd><a href="#" data-conta="${t.para}" class="mono-id">${t.para}</a> · ${esc(estado.porId[t.para].titular)} · score ${fmtNum(estado.porId[t.para].score,1)}</dd>
        <dt>Valor</dt><dd>${fmtBRL(t.valor)}</dd>
        <dt>Data</dt><dd>${fmtData(t.data)}</dd>
        <dt>Hora</dt><dd>${t.hora}</dd>
        <dt>Tipo</dt><dd>${esc(t.tipo)}</dd>
        <dt>Status</dt><dd>${pill(t.status)}</dd>
      </dl>
      <p style="font-size:12px;color:var(--ink-3)">O status da transação herda a maior classificação das duas contas; não indica irregularidade da operação.</p>
      <h4 style="margin:18px 0 8px;font-size:13.5px">Conexões relacionadas (${relacionadas.length})</h4>
      <div class="table-wrap" style="border:1px solid var(--line);border-radius:8px;max-height:220px;overflow:auto">
      <table><thead><tr><th>ID</th><th>Data</th><th>Origem</th><th>Destino</th><th class="num">Valor</th></tr></thead><tbody>
      ${relacionadas.slice(0,12).map(r=>`<tr><td class="mono-id">${r.id}</td><td>${fmtData(r.data)}</td><td>${r.de}</td><td>${r.para}</td><td class="num">${fmtBRL(r.valor)}</td></tr>`).join("")}
      </tbody></table></div>`);
  }

  function init(){
    const contaSel = el("txConta").value, tipoSel = el("txTipo").value;
    el("txConta").innerHTML = `<option value="">Todas</option>` + estado.dados.contas.map(c=>c.id).sort().map(c=>`<option>${c}</option>`).join("");
    const tipos = [...new Set(estado.dados.transacoes.map(t=>t.tipo))].sort();
    el("txTipo").innerHTML = `<option value="">Todos</option>` + tipos.map(t=>`<option>${esc(t)}</option>`).join("");
    el("txConta").value = contaSel; el("txTipo").value = tipos.includes(tipoSel) ? tipoSel : "";
    if(!ligado){
      ligado = true;
      ["txSearch","txConta","txStatus","txTipo","txMin"].forEach(id =>
        el(id).addEventListener("input", ()=>{ pagina=1; render(); }));
      el("txReset").addEventListener("click", ()=>{
        ["txSearch","txMin","txConta","txStatus","txTipo"].forEach(id=>el(id).value="");
        pagina=1; render();
      });
      el("txPager").addEventListener("click", e=>{
        const b = e.target.closest("button[data-pg]"); if(!b||b.disabled) return;
        pagina = parseInt(b.dataset.pg,10); render();
      });
      el("txBody").addEventListener("click", e=>{
        const tr = e.target.closest("tr[data-tx]"); if(tr) detalhe(tr.dataset.tx);
      });
    }
    render();
  }
  return {init, render, detalhe};
})();

/* ---------------------------------------------------------
   6. REDE DE TRANSAÇÕES (layout de forças animado + SVG)
   --------------------------------------------------------- */
const rede = (() => {
  const W=1000, H=620;
  let nos = [], arestas = [], zoom = 1, mostrarRotulos = true, corPor = "status", focoCom = "";
  let arrastando = null, animacao = null;
  const posicoes = {};   // mantém posições entre recálculos: a rede "se move" após uma simulação

  function preparar(reiniciar=false){
    const d = estado.dados, nCom = d.comunidades.length || 1;
    nos = d.contas.map((c,i)=>{
      const p = !reiniciar && posicoes[c.id];
      if(p) return {...c, x:p.x, y:p.y};
      // posição inicial agrupada por comunidade para o layout convergir mais rápido
      const a = ((c.com-1)/nCom)*Math.PI*2, j = (i*2.399)%(Math.PI*2);
      return {...c, x: W/2 + Math.cos(a)*260 + Math.cos(j)*45, y: H/2 + Math.sin(a)*200 + Math.sin(j)*45};
    });
    const porId = Object.fromEntries(nos.map(n=>[n.id,n]));
    const simuladas = new Set(d.transacoes.filter(t=>t.simulada).map(t=>t.de+">"+t.para));
    arestas = d.rede.arestas.map(a=>({de:porId[a.de], para:porId[a.para], qtd:a.quantidade, valor:a.valor_total,
      sim: simuladas.has(a.de+">"+a.para)}));
  }

  // Fruchterman–Reingold, executado em pequenos passos por quadro (animação)
  function passo(temp){
    const k = Math.sqrt((W*H)/nos.length)*0.50;
    nos.forEach(v=>{v.dx=0; v.dy=0;});
    for(let i=0;i<nos.length;i++) for(let j=i+1;j<nos.length;j++){
      const a=nos[i], b=nos[j];
      let dx=a.x-b.x, dy=a.y-b.y, d=Math.hypot(dx,dy)||0.01;
      // repulsão extra quando os círculos (e rótulos) se sobrepõem
      const f = (k*k)/d * (d < raio(a)+raio(b)+22 ? 4 : 1); dx/=d; dy/=d;
      a.dx+=dx*f; a.dy+=dy*f; b.dx-=dx*f; b.dy-=dy*f;
    }
    arestas.forEach(e=>{
      let dx=e.de.x-e.para.x, dy=e.de.y-e.para.y, d=Math.hypot(dx,dy)||0.01;
      const f=(d*d)/k; dx/=d; dy/=d;
      e.de.dx-=dx*f; e.de.dy-=dy*f; e.para.dx+=dx*f; e.para.dy+=dy*f;
    });
    nos.forEach(v=>{
      // leve gravidade ao centro: componentes desconexas não fogem da tela
      v.dx += (W/2-v.x)*0.25; v.dy += (H/2-v.y)*0.45;
      if(arrastando && arrastando.no===v) return;
      const d = Math.hypot(v.dx,v.dy)||0.01;
      v.x = Math.max(55, Math.min(W-90, v.x + (v.dx/d)*Math.min(d,temp)));
      v.y = Math.max(45, Math.min(H-45, v.y + (v.dy/d)*Math.min(d,temp)));
      posicoes[v.id] = {x:v.x, y:v.y};
    });
  }

  function animar(iteracoes=300, temp0=W/10){
    cancelAnimationFrame(animacao);
    let it = 0, temp = temp0;
    const quadro = () => {
      for(let s=0; s<6 && it<iteracoes; s++, it++){ passo(temp); temp *= 0.985; }
      desenhar();
      if(it<iteracoes) animacao = requestAnimationFrame(quadro);
    };
    quadro();
  }

  const raio = n => 8 + Math.min(n.degree,14)*1.25;
  const corNo = n => corPor==="com" ? corCom(n.com) : corStatus(estado.porId[n.id].status);

  function desenhar(){
    const svg = el("graph");
    if(!nos.length) return;
    const maior = nos.reduce((a,b)=>a.score>b.score?a:b);
    const cores = ["var(--ink-3)","var(--amber)","var(--red)","var(--green)"];
    const defs = `<defs>${cores.map((c,i)=>
        `<marker id="seta${i}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
           <path d="M0,0 L10,5 L0,10 Z" fill="${c}"/></marker>`).join("")}</defs>`;
    const apagado = n => focoCom && String(n.com)!==focoCom;

    const linhas = arestas.map(e=>{
      const r2 = raio(e.para)+6, dx=e.para.x-e.de.x, dy=e.para.y-e.de.y, d=Math.hypot(dx,dy)||1;
      const x2 = e.para.x - (dx/d)*r2, y2 = e.para.y - (dy/d)*r2;
      const x1 = e.de.x + (dx/d)*(raio(e.de)+2), y1 = e.de.y + (dy/d)*(raio(e.de)+2);
      const st = [estado.porId[e.de.id].status, estado.porId[e.para.id].status];
      let alerta = st.includes("Alta relevância") ? 2 : st.includes("Em análise") ? 1 : 0;
      if(e.sim) alerta = 3;
      const cor = ["var(--line)","var(--amber)","var(--red)","var(--green)"][alerta];
      const op = (apagado(e.de)||apagado(e.para)) ? .12 : .85;
      return `<line x1="${x1.toFixed(1)}" y1="${y1.toFixed(1)}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}"
        stroke="${cor}" stroke-width="${e.sim?3:1 + Math.min(e.valor/15000,2.2)}" ${e.sim?'stroke-dasharray="6 4"':""} marker-end="url(#seta${alerta})" opacity="${op}"><title>${e.de.id} → ${e.para.id}: ${e.qtd} transação(ões) · ${fmtBRL(e.valor)}</title></line>`;
    }).join("");

    const circulos = nos.map(n=>{
      const r = raio(n), destaque = n.id===maior.id || estado.destaque.has(n.id);
      const cor = corNo(n);
      return `<g class="node" data-id="${n.id}" transform="translate(${n.x.toFixed(1)},${n.y.toFixed(1)})" opacity="${apagado(n)?.18:1}">
        ${destaque?`<circle r="${r+7}" fill="none" stroke="${estado.destaque.has(n.id)?"var(--green)":cor}" stroke-width="2" opacity=".6"/>`:""}
        <circle r="${r}" fill="${cor}" stroke="var(--surface)" stroke-width="2.5"/>
        <text y="3.5" text-anchor="middle" style="fill:#fff" font-size="9">${n.degree}</text>
        ${mostrarRotulos?`<text y="${r+12}" text-anchor="middle">${n.id}</text>`:""}
      </g>`;
    }).join("");

    const cx=W/2, cy=H/2, s=zoom;
    svg.setAttribute("viewBox", `${cx-(W/2)/s} ${cy-(H/2)/s} ${W/s} ${H/s}`);
    svg.innerHTML = defs + `<g>${linhas}</g><g>${circulos}</g>`;
  }

  function legenda(){
    el("legenda").innerHTML = corPor==="com"
      ? estado.dados.comunidades.map(c=>`<span><i style="background:${corCom(c.id)}"></i>Comunidade ${c.id}</span>`).join("")
      : `<span><i style="background:var(--blue)"></i>Normal / Revisar</span>
         <span><i style="background:var(--amber)"></i>Em análise</span>
         <span><i style="background:var(--red)"></i>Alta relevância estrutural</span>
         <span><i style="background:var(--green)"></i>Conexão simulada</span>`;
  }

  function painel(id){
    const c = estado.porId[id];
    const envia = estado.dados.transacoes.filter(t=>t.de===id), recebe = estado.dados.transacoes.filter(t=>t.para===id);
    const unicos = l => [...new Set(l)].join(", ") || "—";
    ui.drawer(`Conta ${c.id}`, `
      <div style="margin-bottom:14px">${pill(c.status)} <span style="font-size:12px;color:var(--ink-3)">${esc(c.titular)}</span></div>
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
    const d = estado.dados, n = d.contas.length, m = d.rede.arestas.length;
    const top = [...d.contas].sort((a,b)=>b.betw-a.betw)[0];
    el("netStats").innerHTML = `
      <h3 style="margin:0 0 12px;font-size:14.5px">Resumo da rede</h3>
      <dl class="kv" style="grid-template-columns:190px 1fr;font-size:12.5px">
        <dt>Nós (contas)</dt><dd>${n}</dd>
        <dt>Conexões dirigidas distintas</dt><dd>${m}</dd>
        <dt>Transações</dt><dd>${d.transacoes.length}</dd>
        <dt>Densidade do grafo</dt><dd>${fmtNum(m/(n*(n-1)),3)}</dd>
        <dt>Maior intermediação</dt><dd><a href="#" data-conta="${top.id}" class="mono-id">${top.id}</a> · betweenness ${fmtNum(top.betw,3)}</dd>
        <dt>Comunidades (Louvain)</dt><dd>${d.dashboard.total_comunidades} · modularidade ${fmtNum(d.dashboard.modularidade_louvain,3)}</dd>
        <dt>Componentes conexas</dt><dd>${d.espectral.componentes_conexas}</dd>
      </dl>`;
  }

  function interacoes(){
    const svg = el("graph"), tip = el("tip");
    svg.addEventListener("mousemove", e=>{
      const g = e.target.closest(".node");
      if(!g || arrastando){ tip.style.opacity=0; return; }
      const c = estado.porId[g.dataset.id];
      tip.innerHTML = `<b>Conta ${c.id}</b>
        <div>Score<span>${fmtNum(c.score,1)}</span></div>
        <div>Degree<span>${c.degree} (${c.inDeg} in / ${c.outDeg} out)</span></div>
        <div>Betweenness<span>${fmtNum(c.betw,3)}</span></div>
        <div>Closeness<span>${fmtNum(c.close,3)}</span></div>
        <div>Flow<span>${fmtBRL(c.flow)}</span></div>
        <div>Comunidade<span>${c.com}</span></div>
        <div>Status<span>${c.status}</span></div>`;
      tip.style.left = (e.clientX+14)+"px"; tip.style.top = (e.clientY+14)+"px"; tip.style.opacity=1;
    });
    svg.addEventListener("mouseleave", ()=> tip.style.opacity=0);

    const pos = e => {
      const r = svg.getBoundingClientRect(), vb = svg.viewBox.baseVal;
      return {x: vb.x + (e.clientX-r.left)/r.width*vb.width, y: vb.y + (e.clientY-r.top)/r.height*vb.height};
    };
    svg.addEventListener("pointerdown", e=>{
      const g = e.target.closest(".node"); if(!g) return;
      arrastando = {no: nos.find(n=>n.id===g.dataset.id), movido:false};
      svg.setPointerCapture(e.pointerId);
    });
    svg.addEventListener("pointermove", e=>{
      if(!arrastando) return;
      const p = pos(e); arrastando.no.x = p.x; arrastando.no.y = p.y; arrastando.movido = true;
      posicoes[arrastando.no.id] = {x:p.x, y:p.y};
      desenhar();
    });
    svg.addEventListener("pointerup", ()=>{
      if(arrastando && !arrastando.movido) painel(arrastando.no.id);
      arrastando = null;
    });

    el("zIn").onclick = ()=>{ zoom = Math.min(zoom*1.2, 2.6); desenhar(); };
    el("zOut").onclick = ()=>{ zoom = Math.max(zoom/1.2, 0.6); desenhar(); };
    el("zReset").onclick = ()=>{ zoom = 1; preparar(true); animar(); };
    el("corPor").onchange = e=>{ corPor = e.target.value; legenda(); desenhar(); };
    el("focoCom").onchange = e=>{ focoCom = e.target.value; desenhar(); };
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
          ${casos.length>4?`<br><span style="color:var(--ink-3)">+ ${casos.length-4} outros</span>`:""}</div>
          <div class="chip-row" style="margin-top:10px"><span class="chip">Critério: ${esc(casos[0]?.criterio || "—")}</span></div></div>`;
      }).join("");
  }

  function comunidades(){
    const d = estado.dados;
    el("comNota").innerHTML = `Comunidades obtidas pelo <strong>algoritmo de Louvain</strong> (NetworkX, grafo não direcionado, peso = número de transferências, semente 42). Modularidade: <strong>${fmtNum(d.dashboard.modularidade_louvain,3)}</strong>. O resultado pode diferir das comunidades planejadas na planilha.`;
    el("comunidadesGrid").innerHTML = d.comunidades.map(g=>`
      <div class="card" style="border-top:3px solid ${corCom(g.id)}"><div class="card-head"><div><h3>Comunidade ${g.id}</h3><p>${g.contas.join(" · ")}</p></div></div>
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
        const resposta = await api("/api/matrizes?dias=" + estado.periodo);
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

  let ligado = false;
  function init(){
    interacoes();
    el("redeTabs").addEventListener("click", e=>{
      const b = e.target.closest("button[data-tab]"); if(!b) return;
      [...el("redeTabs").children].forEach(x=>x.classList.toggle("active", x===b));
      ["grafo","padroes","comunidades","matriz"].forEach(t =>
        el("tab-"+t).style.display = t===b.dataset.tab ? "" : "none");
      if(b.dataset.tab==="matriz") matrizes();
    });
    el("matSel").addEventListener("change", matrizes);
    ligado = true;
  }
  function atualizar(){
    if(!ligado) init();
    const primeira = !Object.keys(posicoes).length;
    preparar(); legenda(); estatisticas(); padroes(); comunidades();
    if(el("redeTabs").querySelector("button[data-tab='matriz'].active")) matrizes();
    primeira ? animar(320) : animar(90, 18);
  }
  function rotulos(v){ mostrarRotulos = v; desenhar(); }
  return {atualizar, redesenhar: desenhar, rotulos};
})();

/* ---------------------------------------------------------
   7. CONTAS EM ANÁLISE
   --------------------------------------------------------- */
const contas = (() => {
  let ligado = false;
  function render(){
    const minScore = +el("fScore").value, minDeg = +el("fDeg").value;
    const com = el("fCom").value, st = el("fStat").value;
    el("scoreOut").textContent = minScore; el("degOut").textContent = minDeg;

    const lista = [...estado.dados.contas]
      .filter(c => c.score>=minScore && c.degree>=minDeg && (!com||String(c.com)===com) && (!st||c.status===st))
      .sort((a,b)=>b.score-a.score);

    el("contasBody").innerHTML = lista.length ? lista.map(c=>`
      <tr class="clickable" data-conta="${c.id}">
        <td style="color:var(--ink-3)">${c.ranking}</td>
        <td class="mono-id">${c.id}</td>
        <td class="num"><strong>${fmtNum(c.score,1)}</strong></td>
        <td class="num">${c.degree}</td>
        <td class="num">${c.inDeg} / ${c.outDeg}</td>
        <td class="num">${fmtNum(c.betw,3)}</td>
        <td class="num">${fmtNum(c.close,3)}</td>
        <td class="num">${fmtBRL(c.flow)}</td>
        <td class="num">${fmtNum(c.imbalance,3)}</td>
        <td class="num">${c.com}</td>
        <td>${pill(c.status)}</td></tr>`).join("")
      : `<tr><td colspan="11" class="empty">Nenhuma conta atende a esses critérios. Reduza o score ou o degree mínimo.</td></tr>`;
  }
  function init(){
    const sel = el("fCom").value;
    el("fCom").innerHTML = `<option value="">Todas</option>` + estado.dados.comunidades.map(c=>`<option value="${c.id}">Comunidade ${c.id}</option>`).join("");
    el("fCom").value = estado.dados.comunidades.some(c=>String(c.id)===sel) ? sel : "";
    el("fDeg").max = Math.max(...estado.dados.contas.map(c=>c.degree), 1);
    if(!ligado){ ligado = true; ["fScore","fDeg","fCom","fStat"].forEach(id=>el(id).addEventListener("input", render)); }
    render();
  }
  return {init, render};
})();

/* ---------------------------------------------------------
   8. DETALHE DA CONTA
   --------------------------------------------------------- */
const detalheConta = (() => {
  const nomes = {degree:"Degree", betweenness:"Betweenness", closeness:"Closeness", flow:"Flow", imbalance:"Imbalance"};
  const api = {atual:null, render};
  async function carregarCaso(id){
    const card=el("investigacaoCard");
    try{
      const r=await window.NEXO.api("/api/casos/"+encodeURIComponent(id));
      card.hidden=false;
      el("invSituacao").value=r.caso?.situacao||"pendente";
      el("invHistorico").innerHTML=r.historico.map(h=>'<li><strong>'+esc(h.situacao)+'</strong> · '+esc(h.usuario)+' · '+fmtDataHora(h.criado_em)+'<p>'+esc(h.comentario)+'</p></li>').join("")||"<li>Nenhum registro de investigação para esta conta.</li>";
      el("formInvest").onsubmit=async e=>{
        e.preventDefault();
        try{
          await window.NEXO.api("/api/casos/"+encodeURIComponent(id),{method:"POST",body:JSON.stringify({
            situacao:el("invSituacao").value,comentario:el("invComentario").value.trim()
          })});
          el("invComentario").value="";
          await carregarCaso(id);
          window.NEXO.ui.toast("Registro de investigação salvo.");
        }catch(err){window.NEXO.ui.toast(esc(err.message),true);}
      };
    }catch(err){
      card.hidden=true;
    }
  }
  function render(id){
    api.atual = id;
    const c = estado.porId[id], d = estado.dados, pesos = d.simulacao.pesos;
    const enviadas = d.transacoes.filter(t=>t.de===id);
    const recebidas = d.transacoes.filter(t=>t.para===id);
    const volume = enviadas.concat(recebidas).reduce((a,t)=>a+t.valor,0);

    const resumo = c.status==="Alta relevância"
      ? "A conta apresenta elevada conectividade e posição relevante na estrutura da rede analisada. Os indicadores sugerem que ela necessita investigação complementar."
      : c.status==="Em análise"
      ? "A conta apresenta indicadores acima da média da rede, com posição intermediária entre diferentes grupos de contas."
      : "A conta apresenta comportamento estrutural compatível com a média da rede analisada no período.";

    const composicao = Object.keys(nomes).map(k=>{
      const contrib = 100*pesos[k]*c.normalizado[k];
      return `<div style="display:grid;grid-template-columns:110px 1fr 120px;gap:10px;align-items:center;font-size:12.5px;margin-bottom:7px">
        <span>${nomes[k]}</span>
        <div style="background:var(--bg);border-radius:4px;height:10px;overflow:hidden"><div style="width:${(c.normalizado[k]*100).toFixed(1)}%;height:100%;background:var(--blue)"></div></div>
        <span style="color:var(--ink-3)">${fmtNum(c.normalizado[k],3)} × ${pesos[k]} = <b style="color:var(--ink)">${fmtNum(contrib,1)}</b></span></div>`;
    }).join("");

    const linhas = (lista, campo) => lista.length ? lista.map(t=>`<tr class="clickable" data-conta="${t[campo]}"><td class="mono-id">${t[campo]}</td><td>${fmtData(t.data)}</td><td>${esc(t.tipo)}</td><td class="num">${fmtBRL(t.valor)}</td></tr>`).join("")
      : `<tr><td colspan="4" class="empty">Nenhuma no período.</td></tr>`;

    el("contaDetalhe").innerHTML = `
      <div style="display:flex;align-items:flex-start;gap:16px;flex-wrap:wrap;margin-bottom:18px">
        <div>
          <div style="font-size:12px;color:var(--ink-3)">Conta · ranking #${c.ranking} de ${d.contas.length}</div>
          <h2 style="margin:2px 0 6px;font-size:26px;letter-spacing:-.02em">${c.id}</h2>
          <div>${pill(c.status)} <span style="font-size:12.5px;color:var(--ink-3);margin-left:8px">${esc(c.titular)} · aberta em ${fmtData(c.data_abertura)} · comunidade ${c.com}</span></div>
        </div>
        <div style="flex:1"></div>
        <button class="btn ghost" data-goto="contas">Voltar ao ranking</button>
        <button class="btn ghost" data-simular="${c.id}">Simular transação</button>
        <button class="btn" data-goto="rede">Ver na rede</button>
      </div>

      <div class="grid g4">
        <div class="kpi"><h4>Degree</h4><div class="val">${c.degree}</div><div class="sub">${c.inDeg} entradas · ${c.outDeg} saídas (contas distintas)</div></div>
        <div class="kpi"><h4>Betweenness</h4><div class="val">${fmtNum(c.betw,3)}</div><div class="sub">intermediação normalizada</div></div>
        <div class="kpi"><h4>Closeness</h4><div class="val">${fmtNum(c.close,3)}</div><div class="sub">proximidade de saída</div></div>
        <div class="kpi ${c.status==="Alta relevância"?"alert":c.status==="Em análise"?"warn":""}"><h4>Score NEXO*</h4><div class="val">${fmtNum(c.score,1)}</div><div class="sub">indicador provisório</div></div>
      </div>

      <div class="grid g2 mt">
        <div class="card"><div class="card-head"><div><h3>Resumo estrutural</h3></div></div>
          <div class="card-body"><p style="margin:0;font-size:13.5px;line-height:1.7">${resumo}</p>
          <p style="margin:12px 0 0;font-size:12px;color:var(--ink-3)">Entrada ${fmtBRL(c.entrada)} · Saída ${fmtBRL(c.saida)} · Imbalance ${fmtNum(c.imbalance,3)} · Autovetor ${fmtNum(c.eig,3)} · Volume no período ${fmtBRL(volume)}</p></div></div>
        <div class="card"><div class="card-head"><div><h3>Composição do score</h3><p>minmax(métrica) × peso × 100</p></div></div>
          <div class="card-body">${composicao}</div></div>
      </div>

      <div class="grid g2 mt">
        <div class="card"><div class="card-head"><div><h3>Contas que enviaram valores</h3><p>${recebidas.length} transferências recebidas</p></div></div>
          <div class="table-wrap"><table><thead><tr><th>Conta</th><th>Data</th><th>Tipo</th><th class="num">Valor</th></tr></thead><tbody>${linhas(recebidas,"de")}</tbody></table></div></div>
        <div class="card"><div class="card-head"><div><h3>Contas que receberam valores</h3><p>${enviadas.length} transferências enviadas</p></div></div>
          <div class="table-wrap"><table><thead><tr><th>Conta</th><th>Data</th><th>Tipo</th><th class="num">Valor</th></tr></thead><tbody>${linhas(enviadas,"para")}</tbody></table></div></div>
      </div>

      <div class="card mt"><div class="card-head"><div><h3>Volume de transações ao longo do tempo</h3><p>Soma movimentada pela conta por semana (S-0 = semana da data de referência)</p></div></div>
        <div class="card-body"><div id="contaHist"></div></div></div>

      <div class="card mt" id="investigacaoCard" hidden>
        <div class="card-head"><div><h3>Investigação humana</h3><p>Registre a situação e o motivo da verificação; o indicador não constitui prova.</p></div></div>
        <div class="card-body">
          <form id="formInvest" class="form-grid">
            <div class="field"><label for="invSituacao">Situação</label><select id="invSituacao"><option value="pendente">Pendente</option><option value="em_verificacao">Em verificação</option><option value="verificado">Verificado</option><option value="encerrado">Encerrado</option></select></div>
            <div class="field" style="grid-column:1/-1"><label for="invComentario">Comentário (mínimo 5 caracteres)</label><textarea id="invComentario" rows="3" required></textarea></div>
            <button class="btn" type="submit" id="invSalvar">Salvar registro</button>
          </form>
          <ul class="historico-inv" id="invHistorico"></ul>
        </div>
      </div>
      <p style="font-size:12px;color:var(--ink-3);margin-top:12px">* Score NEXO provisório. A fórmula definitiva será definida, documentada e validada matematicamente pela equipe.</p>`;

    const maxDias = Math.max(...d.transacoes.map(t=>t.dias), 0);
    const nSem = Math.max(1, Math.ceil((estado.periodo || maxDias+1)/7));
    const semanas = Array.from({length:nSem}, (_,s)=>{
      const tx = d.transacoes.filter(t=>(t.de===id||t.para===id) && t.dias>=s*7 && t.dias<(s+1)*7);
      return {rotulo:`S-${s}`, valor: tx.reduce((a,t)=>a+t.valor,0)};
    }).reverse();
    charts.barras(el("contaHist"), semanas);
    carregarCaso(id);
  }
  return api;
})();

/* ---------------------------------------------------------
   9. SIMULADOR
   --------------------------------------------------------- */
const simulador = (() => {
  let ligado = false, verTodas = false;

  function render(){
    const d = estado.dados, sim = d.simulacao;
    const opcoes = d.contas.map(c=>c.id).sort().map(id=>`<option value="${id}">${id} · ${esc(estado.porId[id].titular)}</option>`).join("");
    const de = el("simDe").value, para = el("simPara").value, tipo = el("simTipo").value;
    el("simDe").innerHTML = opcoes; el("simPara").innerHTML = opcoes;
    el("simTipo").innerHTML = sim.tipos_transacao.map(t=>`<option>${esc(t)}</option>`).join("");
    if(de) el("simDe").value = de;
    el("simPara").value = para || "C002";
    if(tipo) el("simTipo").value = tipo;
    if(!el("simData").value) el("simData").value = sim.data_referencia;

    el("simEstado").innerHTML = `<dl class="kv" style="grid-template-columns:170px 1fr;font-size:12.5px">
        <dt>Base original</dt><dd>${d.dashboard.total_contas} contas · ${sim.total_base_original} transações</dd>
        <dt>Transações simuladas</dt><dd>${sim.transacoes_simuladas}</dd>
        <dt>Data de referência</dt><dd>${fmtData(sim.data_referencia)}</dd>
        <dt>Período analisado</dt><dd>${sim.periodo_dias ? `últimos ${sim.periodo_dias} dias` : "base completa"}</dd>
        <dt>Comunidades / modularidade</dt><dd>${d.dashboard.total_comunidades} · ${fmtNum(d.dashboard.modularidade_louvain,3)}</dd>
        <dt>Líder do ranking</dt><dd><a href="#" data-conta="${d.contas[0].id}" class="mono-id">${d.contas[0].id}</a> · score ${fmtNum(d.contas[0].score,1)}</dd>
      </dl>
      <a class="btn ghost sm" style="display:inline-block;margin-top:14px;text-decoration:none" href="/api/exportar?dias=${estado.periodo}">Baixar resultados (JSON)</a>`;

    el("simLista").innerHTML = sim.lista_simuladas.length ? sim.lista_simuladas.map(s=>`
      <tr><td class="mono-id">${s.id_transacao}</td><td>${fmtData(s.data)} ${esc(s.hora)}</td>
        <td><a href="#" data-conta="${s.conta_origem}" class="mono-id">${s.conta_origem}</a></td>
        <td><a href="#" data-conta="${s.conta_destino}" class="mono-id">${s.conta_destino}</a></td>
        <td class="num">${fmtBRL(+s.valor)}</td><td>${esc(s.tipo_transacao)}</td>
        <td class="num"><button class="btn ghost sm" data-remover="${s.id_transacao}">Desfazer</button></td></tr>`).join("")
      : `<tr><td colspan="7" class="empty">Nenhuma transação simulada. A rede está igual à base original.</td></tr>`;
    renderImpacto();
  }

  function renderImpacto(){
    const r = estado.ultimoImpacto;
    el("simVerRede").style.display = r ? "" : "none";
    if(!r){ el("simImpacto").innerHTML = `<tr><td colspan="8" class="empty">Nenhuma transação simulada ainda.</td></tr>`; return; }
    const t = r.transacao;
    const cab = `<tr><td colspan="8" style="background:var(--bg);font-size:12.5px"><b>${t.id_transacao}</b>: ${t.conta_origem} → ${t.conta_destino} · ${fmtBRL(+t.valor)} · ${fmtData(t.data)} ${esc(t.hora)} — ${r.impacto.length} conta(s) afetada(s)</td></tr>`;
    const lista = verTodas ? r.impacto : r.impacto.slice(0,12);
    const mais = r.impacto.length > 12 ? `<tr><td colspan="8" style="text-align:center"><button class="btn ghost sm" id="simVerTodas">${verTodas?"Mostrar só as 12 maiores variações":`Ver todas as ${r.impacto.length} contas`}</button></td></tr>` : "";
    el("simImpacto").innerHTML = cab + (lista.length ? lista.map(i=>`
      <tr class="clickable" data-conta="${i.id}">
        <td class="mono-id">${i.id}${i.id===t.conta_origem||i.id===t.conta_destino?' <span class="chip sim">envolvida</span>':""}</td>
        <td class="num">${fmtNum(i.antes.score,2)}</td><td class="num"><strong>${fmtNum(i.depois.score,2)}</strong></td>
        <td class="num ${i.delta_score>0?"up":"down"}">${i.delta_score>0?"+":""}${fmtNum(i.delta_score,2)}</td>
        <td class="num">#${i.antes.ranking} → #${i.depois.ranking}</td>
        <td class="num">${i.antes.com}${i.antes.com!==i.depois.com?` → <b>${i.depois.com}</b>`:""}</td>
        <td>${pill(i.antes.status)}</td><td>${pill(i.depois.status)}</td></tr>`).join("")
      : `<tr><td colspan="8" class="empty">Nenhuma conta mudou de score, status ou comunidade.</td></tr>`) + mais;
  }

  async function enviar(e){
    e.preventDefault();
    const corpo = {de:el("simDe").value, para:el("simPara").value, valor:el("simValor").value,
                   data:el("simData").value, hora:el("simHora").value, tipo:el("simTipo").value};
    if(corpo.de===corpo.para){ ui.toast("Origem e destino precisam ser contas diferentes.", true); return; }
    el("simEnviar").disabled = true;
    try{
      const r = await api("/api/transacoes", {method:"POST", body:JSON.stringify(corpo)});
      estado.ultimoImpacto = r; verTodas = false;
      estado.destaque = new Set([corpo.de, corpo.para]);
      await carregar();
      const mudaram = r.impacto.filter(i=>i.antes.status!==i.depois.status);
      ui.toast(`Transação ${r.transacao.id_transacao} simulada · ${r.impacto.length} conta(s) com score alterado` +
        (el("swAlerts").classList.contains("on") && mudaram.length
          ? `<br>⚠ Mudança de status: ${mudaram.map(i=>`${i.id} (${i.antes.status} → ${i.depois.status})`).join(", ")}` : ""));
    } catch(err){ ui.toast(esc(err.message), true); }
    finally{ el("simEnviar").disabled = false; }
  }

  function aleatoria(){
    const ids = estado.dados.contas.map(c=>c.id);
    const de = ids[Math.floor(Math.random()*ids.length)];
    let para; do { para = ids[Math.floor(Math.random()*ids.length)]; } while(para===de);
    el("simDe").value = de; el("simPara").value = para;
    el("simValor").value = (500 + Math.random()*29500).toFixed(2);
    el("simData").value = estado.dados.simulacao.data_referencia;
    el("simHora").value = `${String(Math.floor(Math.random()*24)).padStart(2,"0")}:${String(Math.floor(Math.random()*60)).padStart(2,"0")}`;
    const tipos = estado.dados.simulacao.tipos_transacao;
    el("simTipo").value = tipos[Math.floor(Math.random()*tipos.length)];
  }

  async function remover(id){
    try{
      await api(`/api/transacoes/${encodeURIComponent(id)}`, {method:"DELETE"});
      if(estado.ultimoImpacto?.transacao.id_transacao===id){ estado.ultimoImpacto = null; estado.destaque = new Set(); }
      await carregar(); ui.toast(`Transação ${id} desfeita.`);
    } catch(err){ ui.toast(esc(err.message), true); }
  }

  async function restaurar(){
    await api("/api/simulacao/restaurar", {method:"POST"});
    estado.ultimoImpacto = null; estado.destaque = new Set(); el("simData").value = "";
    await carregar(); ui.toast("Base original restaurada (40 contas, 160 transações).");
  }

  function init(){
    if(ligado) return; ligado = true;
    el("simForm").addEventListener("submit", enviar);
    el("simAleatoria").addEventListener("click", aleatoria);
    el("simRestaurar").addEventListener("click", restaurar);
    el("simVerRede").addEventListener("click", ()=>irPara("rede"));
    el("simImpacto").addEventListener("click", e=>{
      if(e.target.id==="simVerTodas"){ verTodas = !verTodas; renderImpacto(); }
    });
    el("simLista").addEventListener("click", e=>{
      const b = e.target.closest("[data-remover]"); if(b) remover(b.dataset.remover);
    });
  }
  return {init, render, prefill(id){ el("simDe").value = id; }};
})();

/* ---------------------------------------------------------
   10. RELATÓRIOS E ARQUITETURA
   --------------------------------------------------------- */
const relatorios = (() => {
  function conteudo(i){
    const d = estado.dados, n = d.contas.length, m = d.rede.arestas.length;
    if(i===0) return `<dl class="kv"><dt>Nós</dt><dd>${n}</dd><dt>Conexões dirigidas</dt><dd>${m}</dd><dt>Transações</dt><dd>${d.transacoes.length}</dd>
      <dt>Densidade</dt><dd>${fmtNum(m/(n*(n-1)),4)}</dd><dt>Comunidades</dt><dd>${d.dashboard.total_comunidades}</dd>
      <dt>Modularidade</dt><dd>${fmtNum(d.dashboard.modularidade_louvain,4)}</dd><dt>Componentes conexas</dt><dd>${d.espectral.componentes_conexas}</dd>
      <dt>Volume total</dt><dd>${fmtBRL(d.dashboard.volume_total)}</dd></dl>`;
    if(i===1) return `<table><thead><tr><th>#</th><th>Conta</th><th class="num">Score</th><th class="num">Degree</th><th class="num">Flow</th><th>Status</th></tr></thead><tbody>
      ${d.contas.slice(0,10).map(c=>`<tr class="clickable" data-conta="${c.id}"><td>${c.ranking}</td><td class="mono-id">${c.id}</td><td class="num">${fmtNum(c.score,1)}</td><td class="num">${c.degree}</td><td class="num">${fmtBRL(c.flow)}</td><td>${pill(c.status)}</td></tr>`).join("")}</tbody></table>`;
    if(i===2) return `<dl class="kv" style="grid-template-columns:180px 1fr">
      ${Object.entries(d.parametros).filter(([k])=>k!=="pesos_score"&&k!=="limiares_ilustrativos").map(([k,v])=>`<dt>${esc(k.replace(/_/g," "))}</dt><dd>${esc(v)}</dd>`).join("")}
      <dt>Pesos</dt><dd>${Object.entries(d.parametros.pesos_score).map(([k,v])=>`${k} ${v}`).join(" · ")}</dd>
      <dt>Limiares</dt><dd>em análise ${d.parametros.limiares_ilustrativos.em_analise} · alta ${d.parametros.limiares_ilustrativos.alta_relevancia}</dd></dl>`;
    if(i===3){
      const M = d.matrizes, ok = b => b ? "✔ confere" : "✖ diverge";
      const Lok = M.L.every((l,a)=>l.every((v,b)=>v===M.D[a][b]-M.A[a][b]));
      const Ls0 = M.L_simetrica.every(l=>Math.abs(l.reduce((x,y)=>x+y,0))<1e-9);
      const sim = M.L_simetrica.every((l,a)=>l.every((v,b)=>v===M.L_simetrica[b][a]));
      const qtd = d.rede.arestas.reduce((a,e)=>a+e.quantidade,0)===d.transacoes.length;
      const zeros = d.espectral.autovalores.filter(v=>v<1e-8).length===d.espectral.componentes_conexas;
      const com = d.comunidades.reduce((a,c)=>a+c.quantidade_contas,0)===n;
      return `<table><tbody>
        <tr><td>L = D − A</td><td>${ok(Lok)}</td></tr>
        <tr><td>L simétrica = Lᵀ</td><td>${ok(sim)}</td></tr>
        <tr><td>Soma das linhas de L simétrica = 0</td><td>${ok(Ls0)}</td></tr>
        <tr><td>Σ quantidades nas arestas = nº de transações</td><td>${ok(qtd)}</td></tr>
        <tr><td>Nº de autovalores nulos = componentes conexas</td><td>${ok(zeros)}</td></tr>
        <tr><td>Comunidades cobrem todas as ${n} contas</td><td>${ok(com)}</td></tr>
        <tr><td>Scores entre 0 e 100</td><td>${ok(d.contas.every(c=>c.score>=0&&c.score<=100))}</td></tr>
      </tbody></table><p style="font-size:12px;color:var(--ink-3)">Conferências executadas no navegador sobre o JSON do backend. A validação completa está em <code>testar.py</code>.</p>`;
    }
    return `<p style="margin-top:0">Exporta todos os resultados atuais (incluindo simulações e período selecionado) em JSON, pronto para Power BI ou para o relatório A3.</p>
      <a class="btn" style="text-decoration:none;display:inline-block" href="/api/exportar?dias=${estado.periodo}">Baixar resultados_nexo.json</a>`;
  }
  const itens = [
    ["Relatório de Rede","Panorama do grafo: número de nós, arestas, densidade, comunidades e conectividade.","Gerado"],
    ["Análise de Contas","Top 10 contas por relevância estrutural, com score e métricas.","Gerado"],
    ["Memorial de Cálculo","Parâmetros matemáticos adotados pelo backend.","Gerado"],
    ["Validação Matemática","Conferências automáticas de consistência das matrizes, espectral e Louvain.","Gerado"],
    ["Exportar resultados","JSON completo para integração (Power BI / Relatório A3).","Disponível"]
  ];
  function init(){
    el("reportGrid").innerHTML = itens.map(([nome,desc,st],i)=>`
      <div class="card"><div class="card-body">
        <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px">
          <h3 style="margin:0 0 6px;font-size:15px">${nome}</h3><span class="pill normal">${st}</span>
        </div>
        <p style="margin:0 0 14px;font-size:12.5px;color:var(--ink-2)">${desc}</p>
        <button class="btn ghost sm" data-rel="${i}">Visualizar</button>
      </div></div>`).join("");
    el("reportGrid").addEventListener("click", e=>{
      const b = e.target.closest("button[data-rel]"); if(!b) return;
      ui.modal(itens[+b.dataset.rel][0], conteudo(+b.dataset.rel));
    });
    el("relExportar").addEventListener("click", e=>{
      const b=e.target.closest("button[data-formato]"); if(!b) return;
      location.href="/api/relatorio?tipo=analise&formato="+encodeURIComponent(b.dataset.formato)+"&dias="+estado.periodo;
    });
  }
  return {init};
})();

const arquitetura = (() => {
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
})();

/* ---------------------------------------------------------
   11. CONFIGURAÇÕES
   --------------------------------------------------------- */
const config = (() => {
  function render(){
    const d = estado.dados;
    el("pesosInfo").innerHTML = Object.entries(d.simulacao.pesos).map(([k,v])=>`<dt>${k}</dt><dd>${v}</dd>`).join("");
    el("sobre").innerHTML = `
      <dt>Versão</dt><dd>0.3 — simulador com backend Python e MySQL</dd>
      <dt>Origem dos dados</dt><dd>${d.simulacao.mysql ? "Tabelas contas/transacoes no MySQL" : "CSVs exportados do Excel"} (${d.dashboard.total_contas} contas, ${d.simulacao.total_base_original} transações)</dd>
      <dt>Cálculo</dt><dd>main.py — NetworkX + NumPy</dd>
      <dt>Servidor</dt><dd>Flask (app.py)</dd>
      <dt>Banco de dados</dt><dd>${esc(d.simulacao.fonte_dados)}${d.simulacao.mysql?" · conexão SSL":" (modo local)"}</dd>
      <dt>Autenticação</dt><dd>CPF/CNPJ + senha (${d.simulacao.mysql ? "tabela usuarios no MySQL" : "SQLite: dados/nexo.db"}), recuperação por e-mail</dd>
      <dt>Usuário atual</dt><dd>${esc(estado.usuario.nome)} · ${esc(estado.usuario.cargo_nome)}</dd>`;
  }
  function init(){
    const aplicar = () => {
      estado.limiares.analise = +el("thrA").value;
      estado.limiares.alta = Math.max(+el("thrB").value, +el("thrA").value+5);
      el("thrAOut").textContent = estado.limiares.analise;
      el("thrBOut").textContent = estado.limiares.alta;
      classificar();
      dashboard.render(); contas.render(); transacoes.render(); rede.redesenhar();
    };
    el("thrA").addEventListener("input", aplicar);
    el("thrB").addEventListener("input", aplicar);
    el("swTheme").addEventListener("click", e=>{
      const on = e.currentTarget.classList.toggle("on");
      document.documentElement.setAttribute("data-theme", on?"dark":"light");
      rede.redesenhar();
    });
    el("swLabels").addEventListener("click", e=> rede.rotulos(e.currentTarget.classList.toggle("on")));
    el("swAlerts").addEventListener("click", e=> e.currentTarget.classList.toggle("on"));
  }
  return {init, render};
})();

/* ---------------------------------------------------------
   12. USUÁRIOS E AUDITORIA (administração)
   --------------------------------------------------------- */
const fmtDataHora = iso => iso ? new Date(iso).toLocaleString("pt-BR",{dateStyle:"short",timeStyle:"short"}) : "—";

const usuarios = (() => {
  let lista = [];
  function render(){
    const busca = el("usrBusca").value.trim().toLowerCase();
    const filtrados = lista.filter(u => !busca || [u.nome,u.documento,u.email].join(" ").toLowerCase().includes(busca)
                                                || u.documento.replace(/\D/g,"").includes(busca.replace(/\D/g,"") || "§"));
    el("usrBody").innerHTML = filtrados.map(u => {
      const eu = u.id === estado.usuario.id;
      return `<tr>
        <td><strong>${esc(u.nome)}</strong>${eu?' <span class="chip">você</span>':""}</td>
        <td>${u.tipo_documento} ${u.documento}</td><td>${esc(u.email)}<div class="note">${u.email_confirmado?"E-mail confirmado":"Aguardando confirmação"}</div></td>
        <td><select class="cargo-select" data-cargo="${u.id}" ${eu?"disabled":""}>
          ${Object.entries(estado.cargos).map(([k,v])=>`<option value="${k}" ${k===u.cargo?"selected":""}>${v}</option>`).join("")}</select></td>
        <td>${u.ativo ? '<span class="pill normal">Ativo</span>' : '<span class="pill alta">Desativado</span>'}</td>
        <td>${fmtDataHora(u.ultimo_login)}</td>
        <td class="num">${eu?"":`<button class="btn ghost sm" data-ativo="${u.id}" data-valor="${!u.ativo}">${u.ativo?"Desativar":"Reativar"}</button>`}</td></tr>`;
    }).join("") || `<tr><td colspan="7" class="empty">Nenhum usuário encontrado.</td></tr>`;
  }
  function matriz(){
    const cargos = Object.keys(estado.cargos);
    const nomes = {consultar:"Consultar dashboard, transações, rede e contas", relatorios:"Relatórios",
      exportar:"Exportar JSON", simular:"Simulador de transações", configurar:"Configurações",
      ver_auditoria:"Auditoria de acessos", gerenciar_usuarios:"Gerenciar usuários e cargos"};
    el("matrizPerm").innerHTML = `<table><thead><tr><th>Permissão</th>${cargos.map(c=>`<th style="text-align:center">${estado.cargos[c]}</th>`).join("")}</tr></thead><tbody>
      ${Object.entries(estado.permissoes).map(([p,cs])=>`<tr><td>${nomes[p]||p}</td>${cargos.map(c=>`<td style="text-align:center">${cs.includes(c)?'<b style="color:var(--green)">✓</b>':'<span style="color:var(--ink-3)">—</span>'}</td>`).join("")}</tr>`).join("")}
      </tbody></table>`;
  }
  async function carregarConvites(){
    const {convites} = await api("/api/convites");
    const agora = Date.now();
    el("convitesBody").innerHTML = convites.map(c => {
      const expirado = new Date(c.expira_em).getTime() <= agora;
      const situacao = c.usado_em ? "Utilizado" : expirado ? "Expirado" : "Pendente";
      return `<tr><td>${esc(c.email)}</td><td>${esc(estado.cargos[c.cargo] || c.cargo)}</td>
        <td>${fmtDataHora(c.criado_em)}</td><td>${fmtDataHora(c.expira_em)}</td>
        <td>${situacao}</td><td>${!c.usado_em ? `<button class="btn ghost sm" data-revogar-convite="${c.id}">Revogar</button>` : "—"}</td></tr>`;
    }).join("") || `<tr><td colspan="6" class="empty">Nenhum convite registrado.</td></tr>`;
  }
  async function carregar(){
    if(!pode("gerenciar_usuarios")) return;
    try{
      lista = (await api("/api/usuarios")).usuarios;
      render(); matriz();
      const cargo = el("conviteCargo");
      cargo.innerHTML = Object.entries(estado.cargos).map(([k,v]) => `<option value="${esc(k)}">${esc(v)}</option>`).join("");
      await carregarConvites();
    } catch(err){ ui.toast(esc(err.message), true); }
  }
  async function alterar(id, dados){
    try{
      const r = await api(`/api/usuarios/${id}`, {method:"PATCH", body:JSON.stringify(dados)});
      ui.toast(`${esc(r.usuario.nome)}: ${r.usuario.cargo_nome} · ${r.usuario.ativo?"ativo":"desativado"}`);
    } catch(err){ ui.toast(esc(err.message), true); }
    carregar();
  }
  function init(){
    el("usrBusca").addEventListener("input", render);
    el("usrBody").addEventListener("change", e=>{
      const s = e.target.closest("[data-cargo]"); if(s) alterar(s.dataset.cargo, {cargo:s.value});
    });
    el("usrBody").addEventListener("click", e=>{
      const b = e.target.closest("[data-ativo]"); if(b) alterar(b.dataset.ativo, {ativo: b.dataset.valor==="true"});
    });
    el("formConviteAdmin").addEventListener("submit", async e=>{
      e.preventDefault();
      const botao = el("conviteEnviar"), erro = el("conviteErro");
      botao.disabled = true; erro.textContent = "";
      try{
        const r = await api("/api/convites", {method:"POST", body:JSON.stringify({
          email:el("conviteEmail").value, cargo:el("conviteCargo").value
        })});
        el("conviteEmail").value = "";
        ui.toast(`Convite enviado para ${esc(r.email)}.`);
        await carregarConvites();
      } catch(err){ erro.textContent = err.message; }
      finally{ botao.disabled = false; }
    });
    el("convitesBody").addEventListener("click", async e=>{
      const b = e.target.closest("[data-revogar-convite]");
      if(!b) return;
      try{
        await api(`/api/convites/${b.dataset.revogarConvite}`, {method:"DELETE"});
        ui.toast("Convite revogado.");
        await carregarConvites();
      } catch(err){ ui.toast(esc(err.message), true); }
    });
  }
  return {init, carregar};
})();

const auditoria = (() => {
  const nomes = {login:"Login", logout:"Logout", login_falhou:"Senha incorreta", login_negado_inativo:"Login de usuário desativado",
    cadastro:"Novo cadastro", cadastro_pendente_confirmacao:"Cadastro aguardando confirmação", email_confirmado:"E-mail confirmado", confirmacao_reenviada:"Confirmação reenviada", email_confirmacao_falhou:"Falha na confirmação por e-mail", recuperacao_solicitada:"Recuperação solicitada", senha_redefinida:"Senha redefinida",
    email_falhou:"Falha no envio de e-mail", login_google:"Login com Google", cadastro_google:"Cadastro com Google", login_google_falhou:"Falha no login Google", backup_criado:"Backup criado", convite_criado:"Convite criado", convite_aceito:"Convite aceito", convite_revogado:"Convite revogado", convite_email_falhou:"Falha no envio de convite", usuario_alterado:"Usuário alterado", acesso_negado:"Acesso negado", admin_criado:"Administrador criado"};
  const alerta = new Set(["login_falhou","login_negado_inativo","email_falhou","email_confirmacao_falhou","login_google_falhou","convite_email_falhou","acesso_negado"]);
  async function carregar(){
    if(!pode("ver_auditoria")) return;
    try{
      const {eventos} = await api("/api/auditoria");
      el("audBody").innerHTML = eventos.map(e=>`<tr>
        <td>${fmtDataHora(e.data)}</td>
        <td>${alerta.has(e.evento)?`<span class="pill analise">${nomes[e.evento]}</span>`:`<span class="pill normal">${nomes[e.evento]||esc(e.evento)}</span>`}</td>
        <td>${e.documento||"—"}</td><td>${esc(e.detalhe||"—")}</td><td>${esc(e.ip||"—")}</td></tr>`).join("")
        || `<tr><td colspan="5" class="empty">Nenhum evento registrado.</td></tr>`;
    } catch(err){ ui.toast(esc(err.message), true); }
  }
  function init(){ el("audAtualizar").addEventListener("click", carregar); }
  return {init, carregar};
})();

/* ---------------------------------------------------------
   13. ROTEADOR E EVENTOS GLOBAIS
   --------------------------------------------------------- */
const titulos = {
  dashboard:"Visão geral", transacoes:"Transações", rede:"Rede de transações",
  contas:"Contas em análise", conta:"Detalhes da conta", simulador:"Simulador de transações",
  risco:"Indicadores de risco", historico:"Cenários e comparação", importacao:"Importar base",
  relatorios:"Relatórios", arquitetura:"Arquitetura do sistema", config:"Configurações",
  usuarios:"Usuários e cargos", auditoria:"Auditoria de acessos"
};

function irPara(pagina, param){
  if(!titulos[pagina]) pagina = "dashboard";
  const perm = PERMISSAO_PAGINA[pagina];
  if(perm && !pode(perm)){
    ui.toast(`O cargo ${estado.usuario.cargo_nome} não tem acesso a esta tela.`, true);
    pagina = "dashboard";
  }
  if(pagina==="usuarios") usuarios.carregar();
  if(pagina==="auditoria") auditoria.carregar();
  window.dispatchEvent(new CustomEvent("nexo:page", {detail: pagina}));
  document.querySelectorAll(".page").forEach(p=>p.classList.remove("active"));
  el("page-"+pagina).classList.add("active");
  el("pageTitle").textContent = titulos[pagina];
  document.querySelectorAll("#nav button").forEach(b=>b.classList.toggle("active", b.dataset.page===pagina));
  if(pagina==="conta" && estado.porId[param]) detalheConta.render(param);
  if(pagina==="rede") rede.redesenhar();
  el("sidebar").classList.remove("open");
  const hash = pagina==="conta" ? `#conta/${param}` : `#${pagina}`;
  if(location.hash !== hash) history.pushState(null, "", hash);
  window.scrollTo({top:0, behavior:"instant"});
}

function rotaAtual(){
  const [pagina, param] = location.hash.slice(1).split("/");
  irPara(pagina || "dashboard", param);
}

async function init(){
  el("overlay").addEventListener("click", e => { if(e.target.id==="overlay") ui.closeModal(); });
  document.addEventListener("keydown", e => { if(e.key==="Escape"){ ui.closeModal(); ui.closeDrawer(); } });
  relatorios.init(); arquitetura.init(); config.init(); simulador.init();

  el("nav").addEventListener("click", e=>{
    const b = e.target.closest("button[data-page]"); if(b) irPara(b.dataset.page);
  });
  // data-conta abre o detalhe; data-goto navega; data-simular pré-preenche o simulador
  document.addEventListener("click", e=>{
    const fechar = e.target.closest("[data-close]");
    if(fechar){ fechar.dataset.close==="modal" ? ui.closeModal() : ui.closeDrawer(); return; }
    const sim = e.target.closest("[data-simular]");
    if(sim){ e.preventDefault(); ui.closeDrawer(); simulador.prefill(sim.dataset.simular); irPara("simulador"); return; }
    const conta = e.target.closest("[data-conta]");
    if(conta){ e.preventDefault(); ui.closeModal(); ui.closeDrawer(); irPara("conta", conta.dataset.conta); return; }
    const goto = e.target.closest("[data-goto]");
    if(goto){ e.preventDefault(); irPara(goto.dataset.goto); }
  });
  window.addEventListener("popstate", rotaAtual);

  el("periodSelect").addEventListener("change", async e=>{
    estado.periodo = +e.target.value;
    el("periodLabel").textContent = estado.periodo ? `últimos ${estado.periodo} dias` : "base completa";
    try{ await carregar(); } catch(err){ ui.toast(esc(err.message), true); }
  });

  el("btnNotif").addEventListener("click", ()=>{
    const alerta = estado.dados.contas.filter(c=>c.status==="Alta relevância"||c.status==="Em análise").slice(0,5);
    ui.modal("Notificações", `<p style="margin-top:0;font-size:13px">Contas acima dos limiares atuais:</p>
      ${alerta.map(c=>`<div class="note" style="margin-bottom:10px">Conta <a href="#" data-conta="${c.id}" class="mono-id">${c.id}</a> — ${c.status} (score ${fmtNum(c.score,1)}). Necessita investigação.</div>`).join("") || "<p>Nenhuma conta acima do limiar.</p>"}
      <p style="font-size:12px;color:var(--ink-3);margin-bottom:0">Alertas gerados a partir do score provisório do backend.</p>`);
  });
  el("btnSair").addEventListener("click", async ()=>{
    await api("/auth/sair", {method:"POST"}).catch(()=>{});
    location.href = "/login";
  });
  usuarios.init(); auditoria.init();
  el("menuToggle").addEventListener("click", ()=> el("sidebar").classList.toggle("open"));

  try{
    await carregarUsuario();
    await carregar();
    rotaAtual();
  } catch(err){
    el("sysStatus").textContent = "Backend indisponível";
    document.querySelector(".content").insertAdjacentHTML("afterbegin",
      `<div class="note warn" style="margin-bottom:16px">Não foi possível carregar os dados do backend: ${esc(err.message)}. Verifique se <code>python app.py</code> está em execução.</div>`);
  }
}

document.addEventListener("DOMContentLoaded", init);
window.NEXO_RECARREGAR = carregar;
window.NEXO = {ui, irPara, estado, api, pode, fmtBRL, fmtNum, esc, carregar};
return window.NEXO;
})();
