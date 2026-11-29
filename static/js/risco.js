/* NEXO — tela de indicadores de risco explicáveis. */
export function criarRisco({el, api, esc, pode, ui, estado, irPara}) {
  const $ = el;
async function carregar(){
  if(!N.pode("investigar")) return;
  try{
    const r=await api("/api/risco?dias="+N.estado.periodo);
    $("riscoAviso").textContent=r.aviso;
    const contagens={};
    r.contas.forEach(c=>c.evidencias.forEach(e=>contagens[e.regra]=(contagens[e.regra]||0)+1));
    const max=Math.max(1,...Object.values(contagens));
    $("riscoPorRegra").innerHTML=Object.entries(r.pesos_regras).map(([nome,peso])=>{
      const qtd=contagens[nome]||0;
      return '<div class="barra-regra" data-regra="'+esc(nome)+'" style="margin:8px 0"><div style="display:flex;justify-content:space-between"><strong>'+esc(nome)+'</strong><span>'+qtd+' conta(s) · peso '+peso+'</span></div><div style="height:8px;background:var(--bg);border-radius:9px;overflow:hidden"><i style="display:block;height:100%;width:'+(qtd/max*100)+'%;background:var(--blue)"></i></div></div>';
    }).join("");
    $("riscoRegrasBody").innerHTML=Object.entries(r.pesos_regras).map(([nome,peso])=>'<tr><td>'+esc(nome)+'</td><td>'+peso+'</td><td>'+(contagens[nome]||0)+'</td></tr>').join("");
    $("riscoBody").innerHTML=r.contas.map(c=>{
      const ev=c.evidencias.map(e=>e.regra+": "+e.evidencia).join(" · ");
      return '<tr data-abrir="'+esc(c.conta)+'" class="clickable"><td class="mono-id">'+esc(c.conta)+'</td><td>'+c.pontos+'</td><td>'+esc(c.nivel)+'</td><td>'+c.evidencias.length+'</td><td>'+esc(ev||"Nenhuma regra acionada")+'</td></tr>';
    }).join("")||'<tr><td colspan="5" class="empty">Nenhum indicador disponível.</td></tr>';
  }catch(e){N.ui.toast(esc(e.message),true);}
}
$("riscoAtualizar").addEventListener("click",carregarRisco);
$("riscoBody").addEventListener("click",e=>{
  const row=e.target.closest("tr[data-abrir]");
  if(row) N.irPara("conta",row.dataset.abrir);
});

  function init(){
    $("riscoAtualizar").addEventListener("click", carregar);
    $("riscoBody").addEventListener("click",e=>{
      const row=e.target.closest("tr[data-abrir]");
      if(row) irPara("conta",row.dataset.abrir);
    });
  }
  return {init, carregar};
}
