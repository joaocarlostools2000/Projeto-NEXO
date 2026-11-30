/* NEXO — módulos de administração: usuários, convites e auditoria. */
export function criarAdministracao({el, estado, esc, fmtDataHora, api, pode, ui}) {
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
    email_falhou:"Falha no envio de e-mail", login_google:"Login com Google", cadastro_google:"Cadastro com Google", login_google_falhou:"Falha no login Google", backup_criado:"Backup criado", convite_criado:"Convite criado", convite_aceito:"Convite aceito", convite_revogado:"Convite revogado", convite_email_falhou:"Falha no envio de convite", usuario_alterado:"Usuário alterado", acesso_negado:"Acesso negado", admin_criado:"Administrador criado", admin_bootstrap_codigo_enviado:"Código de ativação enviado", admin_bootstrap_concluido:"Administrador proprietário ativado", admin_bootstrap_negado:"Código de administrador inválido", admin_bootstrap_email_falhou:"Falha no envio do código de administrador", convite_codigo_negado:"Código de convite inválido"};
  const alerta = new Set(["login_falhou","login_negado_inativo","email_falhou","email_confirmacao_falhou","login_google_falhou","convite_email_falhou","admin_bootstrap_negado","admin_bootstrap_email_falhou","convite_codigo_negado","acesso_negado"]);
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

  return {usuarios, auditoria};
}
