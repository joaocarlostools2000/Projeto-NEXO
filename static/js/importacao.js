/* NEXO — importação segura de bases CSV/XLSX. */
export function criarImportacao({el, api, esc, pode, ui, fmtHora, fmtBRL, carregar}) {
  const $ = el;
let previa=null,nomeArquivo="";
async function carregarBase(){
  if(!pode("importar_base")) return;
  try{
    const b=await api("/api/base");
    $("impBase").innerHTML="<dt>Origem</dt><dd>"+esc(b.fonte)+"</dd><dt>Contas</dt><dd>"+b.contas+"</dd><dt>Transações</dt><dd>"+b.transacoes+"</dd><dt>Importada</dt><dd>"+(b.importada?"Sim":"Não")+"</dd>";
  }catch(e){ui.toast(esc(e.message),true);}
}
function renderPrevia(){
  if(!previa)return;
  const s=previa.resumo;
  $("impResumo").innerHTML='<div class="note '+(previa.valido?"":"warn")+'">'+s.contas+' contas · '+s.transacoes+' transações válidas · '+(s.erros_contas+s.erros_transacoes)+' erro(s). '+esc(previa.aviso)+'</div>';
  const grupos=previa.mapeamento_sugerido||{};
  const cabecalhos=previa.cabecalhos||{};
  const rotulos={id_conta:"ID da conta",tipo_titular:"Tipo de titular",data_abertura:"Data de abertura",id_transacao:"ID da transação",conta_origem:"Conta de origem",conta_destino:"Conta de destino",valor:"Valor",data:"Data",hora:"Hora",tipo_transacao:"Tipo de transação"};
  $("impMapa").innerHTML=["contas","transacoes"].map(grupo=>{
    const headers=cabecalhos[grupo]||[];
    const mapa=grupos[grupo]||{};
    if(!headers.length)return "";
    return '<div class="card mt"><div class="card-head"><div><h4>Mapeamento de '+(grupo==="contas"?"contas":"transações")+'</h4><p>Confira qual coluna da planilha corresponde a cada campo.</p></div></div><div class="card-body form-grid">'+Object.keys(mapa).map(campo=>{
      const selecionado=mapa[campo]||"";
      return '<div class="field"><label for="map_'+campo+'">'+esc(rotulos[campo]||campo)+'</label><select id="map_'+campo+'" data-campo="'+campo+'"><option value="">Não mapear</option>'+headers.map(h=>'<option value="'+esc(h)+'" '+(h===selecionado?"selected":"")+'>'+esc(h)+'</option>').join("")+'</select></div>';
    }).join("")+'</div></div>';
  }).join("");
  $("impPrevia").innerHTML=previa.previa.map((t,i)=>'<tr><td>'+(i+2)+'</td><td>'+esc(t.id_transacao)+'</td><td>'+esc(t.conta_origem)+'</td><td>'+esc(t.conta_destino)+'</td><td>'+fmtBRL(t.valor)+'</td><td class="imp-ok">✔ válida</td></tr>').join("")+previa.erros_transacoes.map(e=>'<tr><td>'+e.linha+'</td><td colspan="5">'+esc(e.erro)+'</td></tr>').join("")+previa.erros_contas.map(e=>'<tr><td>'+e.linha+'</td><td colspan="5">'+esc(e.erro)+'</td></tr>').join("");
  $("impEnviar").disabled=!previa.valido||!$("impAceite").checked;
}
async function previsualizar(){
  const file=$("impArquivo").files[0];
  if(!file){ui.toast("Selecione um arquivo XLSX ou CSV.",true);return;}
  const form=new FormData();form.append("arquivo",file);form.append("mascarar",$("impMascarar").checked?"true":"false");
  const mapeamento={};
  $("impMapa").querySelectorAll("select[data-campo]").forEach(select=>{
    if(select.value)mapeamento[select.dataset.campo]=select.value;
  });
  form.append("mapeamento",JSON.stringify(mapeamento));
  try{
    const response=await fetch("/api/importacao/previa",{method:"POST",headers:{"X-Requested-With":"NEXO"},body:form});
    const body=await response.json().catch(()=>({}));
    if(response.status===401){location.href="/login";return;}
    if(!response.ok&&response.status!==422)throw new Error(body.erro||"Falha ao gerar prévia.");
    previa=body;nomeArquivo=$("impNome").value.trim()||file.name;renderPrevia();
  }catch(e){ui.toast(esc(e.message),true);}
}
async function confirmarImportacao(){
  if(!previa||!previa.valido||!$("impAceite").checked)return;
  try{
    const r=await api("/api/importacao/confirmar",{method:"POST",body:JSON.stringify({aceite:true,nome_arquivo:nomeArquivo,contas:previa.contas,transacoes:previa.transacoes})});
    previa=null;$("impArquivo").value="";$("impNome").value="";$("impAceite").checked=false;$("impEnviar").disabled=true;
    await carregarBase();await carregar();
    ui.toast("Base substituída: "+r.contas+" contas e "+r.transacoes+" transações.");
  }catch(e){ui.toast(esc(e.message),true);}
}
async function carregarHistoricoImportacoes(){
  try{
    const r=await api("/api/importacao/historico");
    $("impHistoricoLista").innerHTML=r.historico.map(h=>"<p>"+esc(h.nome_arquivo)+" · "+h.quantidade_contas+" contas · "+h.quantidade_transacoes+" transações · "+fmtHora(h.criado_em)+"</p>").join("")||'<p class="empty">Nenhuma importação registrada.</p>';
  }catch(e){ui.toast(esc(e.message),true);}
}
function init(){
  $("impPrevisualizar").addEventListener("click",previsualizar);
  $("impAceite").addEventListener("change",renderPrevia);
  $("impEnviar").addEventListener("click",confirmarImportacao);
  $("impHistorico").addEventListener("click",carregarHistoricoImportacoes);
  $("formDemo").addEventListener("submit",async e=>{
    e.preventDefault();
    if(!$("demoConfirmacao").checked){ui.toast("Confirme a restauração da demonstração.",true);return;}
    try{
      await api("/api/base/demonstracao",{method:"POST",body:"{}"});
      $("demoConfirmacao").checked=false;await carregarBase();await carregar();
      ui.toast("Base demonstrativa restaurada.");
    }catch(err){ui.toast(esc(err.message),true);}
  });
}

  return {init, carregarBase, carregarHistorico: carregarHistoricoImportacoes};
}
