/* Animações didáticas da rede: não representam transações reais. */
export function criarAnimacaoRede(){
  const $=id=>document.getElementById(id);
  const sequencias={
    transacao:{
      descricao:"Uma transação tem uma origem e um destino. A seta indica o sentido registrado; o valor e o horário pertencem à operação.",
      nos:[["A001",100,120],["B014",380,120]],
      arestas:[["e1","A001","B014",0]],
      passos:[
        {ativos:[],texto:"Etapa 1 — contas relacionadas, antes de destacar a movimentação."},
        {ativos:["e1"],texto:"Etapa 2 — A001 envia para B014. A seta aponta para a conta de destino."}
      ]
    },
    repasse:{
      descricao:"Uma cadeia estrutural de repasse é uma sequência de conexões. O critério atual identifica caminhos de três transferências; não compara valor nem intervalo de tempo.",
      nos:[["C021",70,120],["C025",245,120],["C036",420,120],["C001",595,120]],
      arestas:[["e1","C021","C025",0],["e2","C025","C036",0],["e3","C036","C001",0]],
      passos:[
        {ativos:[],texto:"Etapa 1 — quatro contas conectadas em sequência."},
        {ativos:["e1"],texto:"Etapa 2 — primeiro movimento: C021 → C025."},
        {ativos:["e1","e2"],texto:"Etapa 3 — segundo movimento: C025 → C036."},
        {ativos:["e1","e2","e3"],texto:"Etapa 4 — terceiro movimento: C036 → C001. O caminho completo é uma cadeia estrutural."}
      ]
    },
    "ida-volta":{
      descricao:"Quando existem registros nos dois sentidos, o grafo mostra duas arestas curvas separadas. Isso não significa que uma única transferência seja bidirecional.",
      nos:[["C010",220,125],["C025",440,125]],
      arestas:[["e1","C010","C025",-34],["e2","C025","C010",34]],
      passos:[
        {ativos:[],texto:"Etapa 1 — duas contas relacionadas."},
        {ativos:["e1"],texto:"Etapa 2 — há um registro de C010 → C025."},
        {ativos:["e1","e2"],texto:"Etapa 3 — existe também outro registro de C025 → C010. São duas direções reais, desenhadas separadamente."}
      ]
    }
  };
  let cy=null, carregando=null, atual="transacao", passo=0, timer=null;
  const reduzir=window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches||false;
  function parar(){
    if(timer!==null){window.clearInterval(timer);timer=null;}
    $("animPlay").textContent="▶ Reproduzir";
    $("animPlay").setAttribute("aria-pressed","false");
  }
  function atualizar(){
    const seq=sequencias[atual], etapa=seq.passos[passo];
    cy.edges().forEach(e=>{
      const ativo=etapa.ativos.includes(e.id());
      e.style({opacity:ativo?1:0.12,"line-color":ativo?"#1B5FA8":"#9AA9B8","target-arrow-color":ativo?"#1B5FA8":"#9AA9B8","width":ativo?4:2});
    });
    cy.nodes().forEach(n=>{
      const participa=etapa.ativos.some(id=>{const e=cy.getElementById(id);return e.length&&(e.data("source")===n.id()||e.data("target")===n.id());});
      n.style({"background-color":participa?"#D99311":"#1B5FA8","border-width":participa?4:2});
    });
    $("animPasso").textContent="Etapa "+(passo+1)+" de "+seq.passos.length;
    $("animDescricao").textContent=etapa.texto;
    [...$("animLista").querySelectorAll("li")].forEach((li,i)=>li.classList.toggle("on",li.querySelector("button")?.dataset.animar===atual));
    cy.resize();cy.fit(undefined,55);
  }
  function montar(){
    if(!cy)return;
    const seq=sequencias[atual];
    cy.elements().remove();
    cy.add([
      ...seq.nos.map(([id,x,y])=>({group:"nodes",data:{id,label:id},position:{x,y}})),
      ...seq.arestas.map(([id,source,target,curva])=>({group:"edges",data:{id,source,target,curva}}))
    ]);
    cy.layout({name:"preset",fit:true,padding:55}).run();
    passo=0;atualizar();
  }
  function selecionar(nome){
    if(!sequencias[nome])return;
    parar();atual=nome;montar();
  }
  function proximo(){
    const seq=sequencias[atual];
    passo=(passo+1)%seq.passos.length;atualizar();
  }
  function reproduzir(){
    if(reduzir){proximo();return;}
    if(timer!==null){parar();return;}
    $("animPlay").textContent="Ⅱ Pausar";
    $("animPlay").setAttribute("aria-pressed","true");
    timer=window.setInterval(()=>{
      const seq=sequencias[atual];
      if(passo===seq.passos.length-1){passo=0;atualizar();}
      else proximo();
    },1800);
  }
  async function garantirGrafo(){
    if(cy)return cy;
    if(carregando)return carregando;
    carregando=(async()=>{
    const {default:cytoscape}=await import("../vendor/cytoscape/cytoscape.esm.min.mjs");
    const container=$("animGrafo");
    cy=cytoscape({
      container,elements:[],minZoom:0.7,maxZoom:1.5,
      style:[
        {selector:"node",style:{"background-color":"#1B5FA8","label":"data(label)","color":"#fff","font-size":14,"font-weight":700,"text-valign":"center","text-halign":"center","width":58,"height":58,"border-width":2,"border-color":"#fff"}},
        {selector:"edge",style:{"curve-style":"unbundled-bezier","control-point-distances":"data(curva)","control-point-weights":0.5,"width":2,"line-color":"#9AA9B8","target-arrow-color":"#9AA9B8","target-arrow-shape":"triangle","arrow-scale":1.2,"opacity":0.12}}
      ],
      layout:{name:"preset",fit:true,padding:40}
    });
    container.cy=cy;
    montar();
    carregando=null;
    return cy;
    })().catch(erro=>{carregando=null;$("animDescricao").textContent="Não foi possível carregar a animação: "+erro.message;throw erro;});
    return carregando;
  }
  function init(){
    $("animLista").addEventListener("click",async e=>{
      const b=e.target.closest("button[data-animar]");if(!b)return;
      await garantirGrafo();selecionar(b.dataset.animar);
    });
    $("padroesGrid").addEventListener("click",async e=>{
      const b=e.target.closest("button[data-animar]");if(!b)return;
      await garantirGrafo();selecionar(b.dataset.animar);
      $("animGrafo").scrollIntoView({behavior:reduzir?"auto":"smooth",block:"center"});
    });
    $("animInicio").addEventListener("click",async()=>{parar();await garantirGrafo();passo=0;atualizar();});
    $("animProximo").addEventListener("click",async()=>{parar();await garantirGrafo();proximo();});
    $("animPlay").addEventListener("click",async()=>{await garantirGrafo();reproduzir();});
    // O Cytoscape pode ser criado enquanto a aba de padrões está oculta.
    // Redimensiona e reenquadra o grafo assim que a aba fica visível.
    $("redeTabs")?.addEventListener("click",async e=>{
      if(!e.target.closest('button[data-tab="padroes"]'))return;
      try{
        await garantirGrafo();
        await new Promise(resolve=>requestAnimationFrame(resolve));
        cy.resize();
        cy.fit(undefined,55);
      }catch(_erro){
        // garantirGrafo já apresenta a mensagem de falha na área da animação.
      }
    });
    window.addEventListener("resize",()=>cy?.resize());
    window.addEventListener("nexo:page",e=>{if(e.detail==="rede")garantirGrafo();});
  }
  return {init,selecionar,parar};
}
