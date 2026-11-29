/* Sessão, perfil e permissões da interface NEXO (ES Module). */
export const PERMISSAO_PAGINA = {
  simulador:"simular", relatorios:"relatorios", config:"configurar",
  usuarios:"gerenciar_usuarios", auditoria:"ver_auditoria",
  risco:"investigar", historico:"simular", importacao:"importar_base"
};

export function criarSessao({api, estado, el}) {
  const pode = permissao => !!estado.usuario?.permissoes.includes(permissao);
  const iniciais = nome => nome.split(/\s+/).filter(Boolean).map(p=>p[0]).slice(0,2).join("").toUpperCase();

  async function carregarUsuario() {
    const r = await api("/auth/eu");
    Object.assign(estado, {usuario:r.usuario, cargos:r.cargos, permissoes:r.permissoes});
    const u = r.usuario;
    el("userNome").textContent = u.nome;
    el("userCargo").textContent = `${u.cargo_nome} · ${u.documento}`;
    el("userAvatar").textContent = el("chipAvatar").textContent = iniciais(u.nome);
    el("chipCargo").textContent = u.cargo_nome;
    document.querySelectorAll("#nav button[data-page]").forEach(b => {
      const perm = PERMISSAO_PAGINA[b.dataset.page];
      b.hidden = perm ? !pode(perm) : false;
    });
    el("navAdmin").hidden = !pode("gerenciar_usuarios") && !pode("ver_auditoria");
    ["simular","exportar"].forEach(p => document.body.classList.toggle("sem-"+p, !pode(p)));
  }

  return {pode, carregarUsuario};
}
