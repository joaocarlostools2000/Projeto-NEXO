/* NEXO — configurações avançadas, preferências e backups. */
export function criarConfiguracoesExtra({el, api, esc, pode, ui, fmtHora}) {
  const $ = el;
let configuracaoRisco=null;
async function carregarConfiguracoes(){
  if(!pode("configurar"))return;
  try{
    configuracaoRisco=await api("/api/parametros-risco");
    const atual=configuracaoRisco.parametros,info=configuracaoRisco.info;
    $("cfgRisco").innerHTML=Object.entries(info).map(([k,v])=>{
      const step=Number.isInteger(v.min)&&Number.isInteger(v.max)?"1":"0.01";
      return '<div class="field"><label for="param_'+k+'">'+esc(v.rotulo)+'</label><input type="number" id="param_'+k+'" data-param="'+k+'" min="'+v.min+'" max="'+v.max+'" step="'+step+'" value="'+atual[k]+'"></div>';
    }).join("");
    const p=(await api("/api/preferencias")).preferencias;
    document.querySelectorAll("#cfgPreferencias [data-pref]").forEach(x=>{if(p[x.dataset.pref]!==undefined)x.value=String(p[x.dataset.pref]);});
    window.dispatchEvent(new CustomEvent("nexo:paleta",{detail:p.paleta==="daltonismo"?"daltonismo":"padrao"}));
    document.querySelectorAll("#cfgPreferencias [data-pref-bool]").forEach(x=>{if(p[x.dataset.prefBool]!==undefined)x.checked=!!p[x.dataset.prefBool];});
  }catch(e){$("cfgRiscoErro").textContent=e.message;}
}
async function salvarConfiguracoesRisco(){
  try{
    const valores={};
    document.querySelectorAll("#cfgRisco input[data-param]").forEach(x=>valores[x.dataset.param]=Number(x.value));
    configuracaoRisco=await api("/api/parametros-risco",{method:"POST",body:JSON.stringify(valores)});
    $("cfgRiscoErro").textContent="Parâmetros salvos.";
    ui.toast("Parâmetros de priorização salvos.");
  }catch(e){$("cfgRiscoErro").textContent=e.message;ui.toast(esc(e.message),true);}
}
  async function carregarBackups(){
    const card=$("cardBackups");
    if(!pode("gerenciar_usuarios")){card.hidden=true;return;}
    card.hidden=false;
    try{
      const r=await api("/api/backups");
      $("backupsBody").innerHTML=r.backups.map(b=>'<tr><td>'+esc(b.nome)+'</td><td>'+fmtHora(b.criado_em)+'</td><td>'+Math.max(1,Math.round(b.tamanho_bytes/1024))+' KB</td><td><a class="btn ghost sm" href="/api/backups/'+encodeURIComponent(b.nome)+'">Baixar</a></td></tr>').join("")||'<tr><td colspan="4" class="empty">Nenhum backup criado.</td></tr>';
      $("backupErro").textContent="";
    }catch(e){$("backupErro").textContent=e.message;}
  }
function init(){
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
      if(preferencias.paleta)window.dispatchEvent(new CustomEvent("nexo:paleta",{detail:preferencias.paleta}));
      ui.toast("Preferências salvas.");
    }catch(e){ui.toast(esc(e.message),true);}
  }
  $("cfgPreferenciasSalvar").addEventListener("click",salvarPreferencias);
  window.addEventListener("nexo:paleta-alterada",e=>{
    const valor=e.detail==="daltonismo"?"daltonismo":"padrao";
    if($("prefPaleta"))$("prefPaleta").value=valor;
    api("/api/preferencias",{method:"PUT",body:JSON.stringify({preferencias:{paleta:valor}})}).catch(()=>{});
  });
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

  $("btnCriarBackup").addEventListener("click",async()=>{
    const botao=$("btnCriarBackup");
    botao.disabled=true;$("backupErro").textContent="";
    try{
      const r=await api("/api/backups",{method:"POST",body:"{}"});
      await carregarBackups();
      ui.toast("Backup criado com sucesso.");
      location.href="/api/backups/"+encodeURIComponent(r.nome);
    }catch(e){$("backupErro").textContent=e.message;}
    finally{botao.disabled=false;}
  });
}

  return {init, carregarConfiguracoes, carregarBackups};
}
