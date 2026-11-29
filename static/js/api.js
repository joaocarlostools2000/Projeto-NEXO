/* Cliente HTTP compartilhado do NEXO (ES Module). */
export function criarApi({carregando=()=>{}, aoNaoAutorizado=()=>{}}={}) {
  return async function api(url, opcoes={}) {
    carregando(true);
    try {
      const resposta = await fetch(url, {
        headers: {"Content-Type":"application/json","X-Requested-With":"NEXO", ...(opcoes.headers||{})},
        ...opcoes
      });
      if (resposta.status === 401) {
        aoNaoAutorizado();
        throw new Error("Sessão expirada.");
      }
      const corpo = await resposta.json().catch(() => ({}));
      if (!resposta.ok) throw new Error(corpo.erro || `Erro ${resposta.status} no servidor`);
      return corpo;
    } finally {
      carregando(false);
    }
  };
}
