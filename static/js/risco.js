/* NEXO — tela de indicadores de risco explicáveis. */
export function criarRisco({el, api, esc, pode, ui, estado, irPara}) {
  const $ = el;
async function carregar(){
  if(!pode("investigar")) return;
  try{
    const params=new URLSearchParams({dias:String(estado.periodo)});
    if(estado.filtroInicio)params.set("inicio",estado.filtroInicio);
    if(estado.filtroFim)params.set("fim",estado.filtroFim);
    const [r, respostaCasos]=await Promise.all([
      api("/api/risco?"+params.toString()),
      api("/api/casos")
    ]);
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
      const ev=c.evidencias.map(e=>'<span class="linha-evidencia">'+esc(e.regra)+': '+esc(e.evidencia)+'</span>').join(" · ");
      return '<tr data-abrir="'+esc(c.conta)+'" class="clickable"><td class="mono-id">'+esc(c.conta)+'</td><td>'+c.pontos+'</td><td>'+esc(c.nivel)+'</td><td>'+c.evidencias.length+'</td><td>'+esc(ev||"Nenhuma regra acionada")+'</td></tr>';
    }).join("")||'<tr><td colspan="5" class="empty">Nenhum indicador disponível.</td></tr>';
    const casosPorConta=Object.fromEntries((respostaCasos.casos||[]).map(c=>[c.conta_id,c]));
    const priorizadas=estado.dados.contas.filter(c=>c.status==="Em análise"||c.status==="Alta relevância").sort((a,b)=>b.score-a.score);
    $("casosBody").innerHTML=priorizadas.map(c=>{
      const caso=casosPorConta[c.id];
      const situacao=caso?.situacao?.replaceAll("_"," ")||"Aguardando registro";
      const atualizado=caso?.atualizado_em?new Date(caso.atualizado_em).toLocaleString("pt-BR",{dateStyle:"short",timeStyle:"short"}):"—";
      return '<tr data-abrir="'+esc(c.id)+'" class="clickable"><td class="mono-id">'+esc(c.id)+'</td><td>'+esc(c.status)+' · '+esc(situacao)+'</td><td>'+esc(caso?.atualizado_por||"—")+'</td><td>'+atualizado+'</td></tr>';
    }).join("")||'<tr><td colspan="4" class="empty">Nenhuma conta está classificada como “Em análise” ou “Alta relevância” neste recorte.</td></tr>';
  }catch(e){ui.toast(esc(e.message),true);}
}
  function init(){
    $("riscoAtualizar").addEventListener("click", carregar);
    ["riscoBody","casosBody"].forEach(id=>$(id).addEventListener("click",e=>{
      const row=e.target.closest("tr[data-abrir]");
      if(row) irPara("conta",row.dataset.abrir);
    }));
  }
  return {init, carregar};
}
