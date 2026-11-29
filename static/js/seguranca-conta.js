/* NEXO — ações de sessão e segurança da conta autenticada. */
export function criarSegurancaConta({el, api, esc, ui, irPara}) {
  const $ = el;
  function init(){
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
  }
  return {init};
}
