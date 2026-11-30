/* NEXO — cenários salvos e comparação entre análises. */
export function criarCenarios({el, api, esc, pode, ui, fmtHora, fmtBRL, carregar, irPara, estado}) {
  const $ = el;
let cenarios=[], grafoA=null, grafoB=null;
const estadoGrafoA={dados:null,porId:{}}, estadoGrafoB={dados:null,porId:{}};
async function atualizarGrafo(containerId, atual, estadoGrafo, dados){
  estadoGrafo.dados=dados;
  estadoGrafo.porId=Object.fromEntries((dados.contas||[]).map(c=>[c.id,c]));
  if(!atual){
    const {criarGrafo}=await import("./grafo.js");
    atual=await criarGrafo($(containerId),{estado:estadoGrafo,aoSelecionar:id=>{
      if(typeof irPara==="function")irPara("conta",id);
    }});
  }
  atual.cy.resize();
  atual.atualizar();
  requestAnimationFrame(()=>{atual.cy.resize();atual.ajustar();});
  return atual;
}
function opcoesCenarios(){
  const base='<option value="base">Base original</option><option value="atual">Simulação atual</option><option value="rascunho">Rascunho atual</option>';
  const fim=estado?.filtroFim||estado?.dados?.simulacao?.data_referencia||"";
  const primeira=(estado?.dados?.transacoes||[]).map(t=>t.data).sort()[0]||fim;
  const inicio=estado?.filtroInicio||primeira;
  const recorte=estado?.filtroInicio||estado?.filtroFim?'<option value="recorte:'+inicio+':'+fim+'">Recorte selecionado</option>':"";
  const salvos=cenarios.map(c=>'<option value="cenario:'+c.id+'">'+esc(c.nome)+' (#'+c.id+')</option><option value="cenario:'+c.id+':base">Base de '+esc(c.nome)+'</option>').join("");
  $("cmpA").innerHTML=base+recorte+salvos;
  $("cmpB").innerHTML='<option value="atual">Simulação atual</option><option value="rascunho">Rascunho atual</option><option value="base">Base original</option>'+recorte+salvos;
}
async function carregarCenarios(){
  if(!pode("simular")) return;
  try{
    cenarios=(await api("/api/cenarios")).cenarios;
    opcoesCenarios();
    $("cenariosLista").innerHTML=cenarios.map(c=>'<div class="note cenario" style="display:flex;align-items:center;justify-content:space-between;gap:12px;margin:8px 0"><span><strong>'+esc(c.nome)+'</strong> · '+fmtHora(c.criado_em)+'</span><span class="filters"><button class="btn ghost sm" data-ver-cenario="'+c.id+'">Ver</button><button class="btn ghost sm" data-restaurar-cenario="'+c.id+'">Restaurar</button><button class="btn ghost sm" data-excluir-cenario="'+c.id+'">Excluir</button></span></div>').join("")||'<p class="empty">Nenhum cenário salvo ainda.</p>';
  }catch(e){ui.toast(esc(e.message),true);}
}
async function salvarCenario(){
  try{
    const r=await api("/api/cenarios",{method:"POST",body:JSON.stringify({nome:$("cnNome").value.trim()})});
    $("cnNome").value="";
    ui.toast("Cenário salvo: "+esc(r.nome));
    await carregarCenarios();
  }catch(e){ui.toast(esc(e.message),true);}
}
async function compararCenarios(){
  try{
    const a=$("cmpA").value,b=$("cmpB").value;
    const r=await api("/api/comparar?a="+encodeURIComponent(a)+"&b="+encodeURIComponent(b));
    const x=r.comparacao,s=r.resumo;
    const maior=[...x.mudancas_contas].filter(c=>c.delta_score!==null).sort((a,b)=>Math.abs(b.delta_score)-Math.abs(a.delta_score))[0];
    $("cmpResultado").innerHTML='<div class="grid g4"><div class="kpi"><h4>Contas comparadas</h4><div class="val">'+x.contas_comparadas+'</div></div><div class="kpi"><h4>Variação de transações</h4><div class="val">'+x.delta_transacoes+'</div></div><div class="kpi"><h4>Variação de volume</h4><div class="val">'+fmtBRL(x.delta_volume)+'</div></div><div class="kpi"><h4>Scores alterados</h4><div class="val">'+s.contas_com_score_alterado+'</div></div></div>'+(maior?'<dl class="kv mt"><dt>Maior variação de score</dt><dd><a href="#" data-conta="'+esc(maior.conta)+'">'+esc(maior.conta)+'</a> · '+maior.delta_score+'</dd></dl>':'')+'<p class="note mt">Comunidades correspondidas pela sobreposição de membros. Os números do Louvain não são identidades permanentes.</p>';
    $("cmpTabela").innerHTML=x.mudancas_contas.map(c=>'<tr data-cmp-conta="'+esc(c.conta)+'" class="clickable"><td class="mono-id">'+esc(c.conta)+'</td><td>'+(c.score_a??"—")+'</td><td>'+(c.score_b??"—")+'</td><td>'+(c.delta_score??"—")+'</td><td>'+(c.ranking_a??"—")+'</td><td>'+(c.ranking_b??"—")+'</td><td>'+esc(c.status_a||"—")+'</td><td>'+esc(c.status_b||"—")+'</td></tr>').join("");
    grafoA?.destruir();grafoB?.destruir();grafoA=null;grafoB=null;
    $("cmpGrafoA").innerHTML='<h4>Análise A · '+esc(a)+'</h4><div id="cmpGrafoACanvas" class="compare-graph" role="img" aria-label="Grafo da análise A"></div>';
    $("cmpGrafoB").innerHTML='<h4>Análise B · '+esc(b)+'</h4><div id="cmpGrafoBCanvas" class="compare-graph" role="img" aria-label="Grafo da análise B"></div>';
    grafoA=await atualizarGrafo("cmpGrafoACanvas",grafoA,estadoGrafoA,r.grafo_a);
    grafoB=await atualizarGrafo("cmpGrafoBCanvas",grafoB,estadoGrafoB,r.grafo_b);
    $("cmpGrafoA").cy=grafoA.cy;$("cmpGrafoB").cy=grafoB.cy;
  }catch(e){ui.toast(esc(e.message),true);}
}
function init(){
  $("cnSalvar").addEventListener("click",salvarCenario);
  $("cenariosAtualizar").addEventListener("click",carregarCenarios);
  $("cmpExecutar").addEventListener("click",compararCenarios);
  $("cmpExportar").addEventListener("click",e=>{
    const botao=e.target.closest("button[data-formato]");
    if(!botao)return;
    const a=$("cmpA").value,b=$("cmpB").value;
    location.href="/api/relatorio?tipo=comparacao&formato="+encodeURIComponent(botao.dataset.formato)+
      "&a="+encodeURIComponent(a)+"&b="+encodeURIComponent(b);
  });
  $("cmpTabela").addEventListener("click",e=>{
    const linha=e.target.closest("tr[data-cmp-conta]");
    if(linha && typeof irPara==="function")irPara("conta",linha.dataset.cmpConta);
  });
  $("cenariosLista").addEventListener("click",async e=>{
    const ver=e.target.closest("[data-ver-cenario]");
    const restaurar=e.target.closest("[data-restaurar-cenario]");
    const excluir=e.target.closest("[data-excluir-cenario]");
    try{
      if(ver){
        const c=await api("/api/cenarios/"+ver.dataset.verCenario);
        ui.modal("Cenário: "+esc(c.nome),"<p>Contas: "+c.payload.resultado.dashboard.total_contas+"</p><p>Transações: "+c.payload.resultado.dashboard.total_transacoes+"</p><p>Volume: "+fmtBRL(c.payload.resultado.dashboard.volume_total)+"</p>");
      }else if(restaurar){
        await api("/api/cenarios/"+restaurar.dataset.restaurarCenario+"/restaurar",{method:"POST",body:"{}"});
        await carregar();await carregarCenarios();ui.toast("Cenário restaurado.");
      }else if(excluir){
        await api("/api/cenarios/"+excluir.dataset.excluirCenario,{method:"DELETE"});
        await carregarCenarios();ui.toast("Cenário excluído.");
      }
    }catch(err){ui.toast(esc(err.message),true);}
  });
}

  return {init, carregar: carregarCenarios, comparar: compararCenarios};
}
