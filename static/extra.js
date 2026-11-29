import "./app.js";
import {criarRisco} from "./js/risco.js";
import {criarCenarios} from "./js/cenarios.js";

/* NEXO — módulos complementares de risco, cenários e importação. */
(function(){
"use strict";
const N=window.NEXO;
if(!N) return;
const $=id=>document.getElementById(id);
const esc=N.esc, api=N.api;
const fmtHora=v=>v?new Date(v).toLocaleString("pt-BR",{dateStyle:"short",timeStyle:"short"}):"—";

const risco = criarRisco({el:$, api, esc, pode:N.pode, ui:N.ui, estado:N.estado, irPara:N.irPara});
risco.init();

const cenarios = criarCenarios({el:$, api, esc, pode:N.pode, ui:N.ui, fmtHora, fmtBRL:N.fmtBRL, carregar:N.carregar});
cenarios.init();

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
  if(e.detail==="risco")risco.carregar();
  if(e.detail==="historico")cenarios.carregar();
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
