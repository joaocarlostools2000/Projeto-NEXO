import "./app.js";

/* NEXO — módulos complementares de risco, cenários e importação. */
(function(){
"use strict";
const N=window.NEXO;
if(!N) return;
const $=id=>document.getElementById(id);
const esc=N.esc, api=N.api;
const fmtHora=v=>v?new Date(v).toLocaleString("pt-BR",{dateStyle:"short",timeStyle:"short"}):"—";

async function carregarRisco(){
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

let cenarios=[];
function opcoesCenarios(){
  const base='<option value="base">Base original</option><option value="atual">Simulação atual</option>';
  const salvos=cenarios.map(c=>'<option value="'+c.id+'">'+esc(c.nome)+' (#'+c.id+')</option>').join("");
  $("cmpA").innerHTML=base+salvos;
  $("cmpB").innerHTML='<option value="atual">Simulação atual</option><option value="base">Base original</option>'+salvos;
}
async function carregarCenarios(){
  if(!N.pode("simular")) return;
  try{
    cenarios=(await api("/api/cenarios")).cenarios;
    opcoesCenarios();
    $("cenariosLista").innerHTML=cenarios.map(c=>'<div class="note" style="display:flex;align-items:center;justify-content:space-between;gap:12px;margin:8px 0"><span><strong>'+esc(c.nome)+'</strong> · '+fmtHora(c.criado_em)+'</span><span class="filters"><button class="btn ghost sm" data-ver-cenario="'+c.id+'">Ver</button><button class="btn ghost sm" data-restaurar-cenario="'+c.id+'">Restaurar</button><button class="btn ghost sm" data-excluir-cenario="'+c.id+'">Excluir</button></span></div>').join("")||'<p class="empty">Nenhum cenário salvo ainda.</p>';
  }catch(e){N.ui.toast(esc(e.message),true);}
}
async function salvarCenario(){
  try{
    const r=await api("/api/cenarios",{method:"POST",body:JSON.stringify({nome:$("cnNome").value.trim()})});
    $("cnNome").value="";
    N.ui.toast("Cenário salvo: "+esc(r.nome));
    await carregarCenarios();
  }catch(e){N.ui.toast(esc(e.message),true);}
}
async function compararCenarios(){
  try{
    const a=$("cmpA").value,b=$("cmpB").value;
    const r=await api("/api/comparar?a="+encodeURIComponent(a)+"&b="+encodeURIComponent(b));
    const x=r.comparacao,s=r.resumo;
    $("cmpResultado").innerHTML='<div class="grid g4"><div class="kpi"><h4>Contas comparadas</h4><div class="val">'+x.contas_comparadas+'</div></div><div class="kpi"><h4>Variação de transações</h4><div class="val">'+x.delta_transacoes+'</div></div><div class="kpi"><h4>Variação de volume</h4><div class="val">'+N.fmtBRL(x.delta_volume)+'</div></div><div class="kpi"><h4>Scores alterados</h4><div class="val">'+s.contas_com_score_alterado+'</div></div></div><p class="note mt">Comunidades correspondidas pela sobreposição de membros. Os números do Louvain não são identidades permanentes.</p>';
    $("cmpTabela").innerHTML=x.mudancas_contas.map(c=>'<tr data-cmp-conta="'+esc(c.conta)+'"><td class="mono-id">'+esc(c.conta)+'</td><td>'+(c.score_a??"—")+'</td><td>'+(c.score_b??"—")+'</td><td>'+(c.delta_score??"—")+'</td><td>'+(c.ranking_a??"—")+'</td><td>'+(c.ranking_b??"—")+'</td><td>'+esc(c.status_a||"—")+'</td><td>'+esc(c.status_b||"—")+'</td></tr>').join("");
  }catch(e){N.ui.toast(esc(e.message),true);}
}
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
$("cenariosLista").addEventListener("click",async e=>{
  const ver=e.target.closest("[data-ver-cenario]");
  const restaurar=e.target.closest("[data-restaurar-cenario]");
  const excluir=e.target.closest("[data-excluir-cenario]");
  try{
    if(ver){
      const c=await api("/api/cenarios/"+ver.dataset.verCenario);
      N.ui.modal("Cenário: "+esc(c.nome),"<p>Contas: "+c.payload.resultado.dashboard.total_contas+"</p><p>Transações: "+c.payload.resultado.dashboard.total_transacoes+"</p><p>Volume: "+N.fmtBRL(c.payload.resultado.dashboard.volume_total)+"</p>");
    }else if(restaurar){
      await api("/api/cenarios/"+restaurar.dataset.restaurarCenario+"/restaurar",{method:"POST",body:"{}"});
      await N.carregar();await carregarCenarios();N.ui.toast("Cenário restaurado.");
    }else if(excluir){
      await api("/api/cenarios/"+excluir.dataset.excluirCenario,{method:"DELETE"});
      await carregarCenarios();N.ui.toast("Cenário excluído.");
    }
  }catch(err){N.ui.toast(esc(err.message),true);}
});

let previa=null,nomeArquivo="";
async function carregarBase(){
  if(!N.pode("importar_base")) return;
  try{
    const b=await api("/api/base");
    $("impBase").innerHTML="<dt>Origem</dt><dd>"+esc(b.fonte)+"</dd><dt>Contas</dt><dd>"+b.contas+"</dd><dt>Transações</dt><dd>"+b.transacoes+"</dd><dt>Importada</dt><dd>"+(b.importada?"Sim":"Não")+"</dd>";
  }catch(e){N.ui.toast(esc(e.message),true);}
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
  $("impPrevia").innerHTML=previa.previa.map((t,i)=>'<tr><td>'+(i+2)+'</td><td>'+esc(t.id_transacao)+'</td><td>'+esc(t.conta_origem)+'</td><td>'+esc(t.conta_destino)+'</td><td>'+N.fmtBRL(t.valor)+'</td><td>✔ válida</td></tr>').join("")+previa.erros_transacoes.map(e=>'<tr><td>'+e.linha+'</td><td colspan="5">'+esc(e.erro)+'</td></tr>').join("")+previa.erros_contas.map(e=>'<tr><td>'+e.linha+'</td><td colspan="5">'+esc(e.erro)+'</td></tr>').join("");
  $("impEnviar").disabled=!previa.valido||!$("impAceite").checked;
}
async function previsualizar(){
  const file=$("impArquivo").files[0];
  if(!file){N.ui.toast("Selecione um arquivo XLSX ou CSV.",true);return;}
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
    previa=body;nomeArquivo=file.name;renderPrevia();
  }catch(e){N.ui.toast(esc(e.message),true);}
}
async function confirmarImportacao(){
  if(!previa||!previa.valido||!$("impAceite").checked)return;
  try{
    const r=await api("/api/importacao/confirmar",{method:"POST",body:JSON.stringify({aceite:true,nome_arquivo:nomeArquivo,contas:previa.contas,transacoes:previa.transacoes})});
    previa=null;$("impArquivo").value="";$("impAceite").checked=false;$("impEnviar").disabled=true;
    await carregarBase();await N.carregar();
    N.ui.toast("Base substituída: "+r.contas+" contas e "+r.transacoes+" transações.");
  }catch(e){N.ui.toast(esc(e.message),true);}
}
async function carregarHistoricoImportacoes(){
  try{
    const r=await api("/api/importacao/historico");
    $("impHistoricoLista").innerHTML=r.historico.map(h=>"<p>"+esc(h.nome_arquivo)+" · "+h.quantidade_contas+" contas · "+h.quantidade_transacoes+" transações · "+fmtHora(h.criado_em)+"</p>").join("")||'<p class="empty">Nenhuma importação registrada.</p>';
  }catch(e){N.ui.toast(esc(e.message),true);}
}
$("impPrevisualizar").addEventListener("click",previsualizar);
$("impAceite").addEventListener("change",renderPrevia);
$("impEnviar").addEventListener("click",confirmarImportacao);
$("impHistorico").addEventListener("click",carregarHistoricoImportacoes);
$("formDemo").addEventListener("submit",async e=>{
  e.preventDefault();
  if(!$("demoConfirmacao").checked){N.ui.toast("Confirme a restauração da demonstração.",true);return;}
  try{
    await api("/api/base/demonstracao",{method:"POST",body:"{}"});
    $("demoConfirmacao").checked=false;await carregarBase();await N.carregar();
    N.ui.toast("Base demonstrativa restaurada.");
  }catch(err){N.ui.toast(esc(err.message),true);}
});
let configuracaoRisco=null;
async function carregarConfiguracoes(){
  if(!N.pode("configurar"))return;
  try{
    configuracaoRisco=await api("/api/parametros-risco");
    const atual=configuracaoRisco.parametros,info=configuracaoRisco.info;
    $("cfgRisco").innerHTML=Object.entries(info).map(([k,v])=>{
      const step=Number.isInteger(v.min)&&Number.isInteger(v.max)?"1":"0.01";
      return '<div class="field"><label for="param_'+k+'">'+esc(v.rotulo)+'</label><input type="number" id="param_'+k+'" data-param="'+k+'" min="'+v.min+'" max="'+v.max+'" step="'+step+'" value="'+atual[k]+'"></div>';
    }).join("");
    const p=(await api("/api/preferencias")).preferencias;
    document.querySelectorAll("#cfgPreferencias [data-pref]").forEach(x=>{if(p[x.dataset.pref]!==undefined)x.value=String(p[x.dataset.pref]);});
    document.querySelectorAll("#cfgPreferencias [data-pref-bool]").forEach(x=>{if(p[x.dataset.prefBool]!==undefined)x.checked=!!p[x.dataset.prefBool];});
  }catch(e){$("cfgRiscoErro").textContent=e.message;}
}
async function salvarConfiguracoesRisco(){
  try{
    const valores={};
    document.querySelectorAll("#cfgRisco input[data-param]").forEach(x=>valores[x.dataset.param]=Number(x.value));
    configuracaoRisco=await api("/api/parametros-risco",{method:"POST",body:JSON.stringify(valores)});
    $("cfgRiscoErro").textContent="Parâmetros salvos.";
    N.ui.toast("Parâmetros de priorização salvos.");
  }catch(e){$("cfgRiscoErro").textContent=e.message;N.ui.toast(esc(e.message),true);}
}
$("cfgRiscoSalvar").addEventListener("click",salvarConfiguracoesRisco);
$("cfgRiscoPadrao").addEventListener("click",()=>{
  if(!configuracaoRisco)return;
  document.querySelectorAll("#cfgRisco input[data-param]").forEach(x=>x.value=configuracaoRisco.padrao[x.dataset.param]);
  $("cfgRiscoErro").textContent="Padrões carregados. Clique em Salvar parâmetros para aplicar.";
});
async function salvarPreferencias(){
  try{
    const preferencias={};
    document.querySelectorAll("#cfgPreferencias [data-pref]").forEach(x=>preferencias[x.dataset.pref]=x.value);
    document.querySelectorAll("#cfgPreferencias [data-pref-bool]").forEach(x=>preferencias[x.dataset.prefBool]=x.checked);
    await api("/api/preferencias",{method:"PUT",body:JSON.stringify({preferencias:preferencias})});
    N.ui.toast("Preferências salvas.");
  }catch(e){N.ui.toast(esc(e.message),true);}
}
$("cfgPreferenciasSalvar").addEventListener("click",salvarPreferencias);
document.querySelector("#prefModal [data-pref-padrao]").addEventListener("click",async()=>{
  $("prefPeriodo").value="0";$("prefPaleta").value="padrao";
  document.querySelector('[data-pref-bool="rotulos_grafo"]').checked=true;
  await salvarPreferencias();
});
["swTheme","swLabels","swAlerts"].forEach(id=>$(id).addEventListener("click",()=>{
  const key={swTheme:"tema_escuro",swLabels:"rotulos_grafo",swAlerts:"alertas"}[id];
  const value=$(id).classList.contains("on");
  api("/api/preferencias",{method:"PUT",body:JSON.stringify({preferencias:{[key]:value}})}).catch(()=>{});
}));
async function carregarBackups(){
  const card=$("cardBackups");
  if(!N.pode("gerenciar_usuarios")){card.hidden=true;return;}
  card.hidden=false;
  try{
    const r=await api("/api/backups");
    $("backupsBody").innerHTML=r.backups.map(b=>'<tr><td>'+esc(b.nome)+'</td><td>'+fmtHora(b.criado_em)+'</td><td>'+Math.max(1,Math.round(b.tamanho_bytes/1024))+' KB</td><td><a class="btn ghost sm" href="/api/backups/'+encodeURIComponent(b.nome)+'">Baixar</a></td></tr>').join("")||'<tr><td colspan="4" class="empty">Nenhum backup criado.</td></tr>';
    $("backupErro").textContent="";
  }catch(e){$("backupErro").textContent=e.message;}
}
$("btnCriarBackup").addEventListener("click",async()=>{
  const botao=$("btnCriarBackup");
  botao.disabled=true;$("backupErro").textContent="";
  try{
    const r=await api("/api/backups",{method:"POST",body:"{}"});
    await carregarBackups();
    N.ui.toast("Backup criado com sucesso.");
    location.href="/api/backups/"+encodeURIComponent(r.nome);
  }catch(e){$("backupErro").textContent=e.message;}
  finally{botao.disabled=false;}
});
window.addEventListener("nexo:page",e=>{
  if(e.detail==="risco")carregarRisco();
  if(e.detail==="historico")carregarCenarios();
  if(e.detail==="importacao"){carregarBase();carregarHistoricoImportacoes();}
  if(e.detail==="config"){carregarConfiguracoes();carregarBackups();}
});

$("btnPrefs").addEventListener("click",()=>N.irPara("config"));
$("btnSenha").addEventListener("click",()=>{
  N.ui.modal("Alterar senha",
    '<form id="formSenha" class="form-grid" autocomplete="off">' +
    '<div class="field"><label for="msAtual">Senha atual</label><input id="msAtual" type="password" required autocomplete="current-password"></div>' +
    '<div class="field"><label for="msNova">Nova senha</label><input id="msNova" type="password" required minlength="8" autocomplete="new-password"></div>' +
    '<div class="field"><label for="msConf">Confirmar nova senha</label><input id="msConf" type="password" required minlength="8" autocomplete="new-password"></div>' +
    '<p id="msErro" class="note warn" style="grid-column:1/-1" hidden></p>' +
    '<button class="btn" id="msSalvar" type="submit">Salvar nova senha</button></form>');
  $("formSenha").addEventListener("submit",async event=>{
    event.preventDefault();
    $("msErro").hidden=true;
    try{
      await api("/auth/alterar-senha",{method:"POST",body:JSON.stringify({
        senha_atual:$("msAtual").value,nova_senha:$("msNova").value,confirmacao:$("msConf").value
      })});
      N.ui.closeModal();
      N.ui.toast("Senha alterada. As outras sessões foram encerradas.");
    }catch(error){
      $("msErro").textContent=error.message;
      $("msErro").hidden=false;
    }
  });
});
$("btnEncerrarSessoes").addEventListener("click",async()=>{
  if(!confirm("Encerrar todas as outras sessões deste usuário?"))return;
  try{
    await api("/auth/encerrar-sessoes",{method:"POST",body:"{}"});
    N.ui.toast("As outras sessões foram encerradas.");
  }catch(error){N.ui.toast(esc(error.message),true);}
});
})();
