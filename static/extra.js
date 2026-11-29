import "./app.js";
import {criarRisco} from "./js/risco.js";
import {criarCenarios} from "./js/cenarios.js";
import {criarImportacao} from "./js/importacao.js";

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

const importacao = criarImportacao({el:$, api, esc, pode:N.pode, ui:N.ui, fmtHora, fmtBRL:N.fmtBRL, carregar:N.carregar});
importacao.init();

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
  if(e.detail==="importacao"){importacao.carregarBase();importacao.carregarHistorico();}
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
