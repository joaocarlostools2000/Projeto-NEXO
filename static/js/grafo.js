/* Renderização da rede com Cytoscape.js 3.34.4.
   A dependência é carregada somente quando a tela de rede é aberta. */
const FORMAS = ["ellipse"];
const CORES = {
  padrao:["#1B5FA8","#D99311","#1E7A5A","#C2263C","#7B4FC4","#0E8A9A","#B5578A","#6B7D1E","#8A5A2B","#4A5A6E","#2F9E44","#E8590C"],
  daltonismo:["#0072B2","#E69F00","#009E73","#D55E00","#CC79A7","#56B4E9","#F0E442","#000000"]
};
const corStatus = (status, paleta="padrao") => paleta==="daltonismo"
  ? (status==="Alta relevância" ? "#D55E00" : status==="Em análise" ? "#E69F00" : status==="Revisar" ? "#56B4E9" : "#0072B2")
  : (status==="Alta relevância" ? "#C2263C" : status==="Em análise" ? "#D99311" : status==="Revisar" ? "#0E8A9A" : "#1B5FA8");
const corRisco = (nivel, paleta="padrao") => paleta==="daltonismo"
  ? (/alt[ao]|cr[ií]tic[ao]/i.test(String(nivel||"")) ? "#D55E00"
    : /m[eé]di[ao]|moderad[ao]/i.test(String(nivel||"")) ? "#E69F00"
    : /baix[ao]/i.test(String(nivel||"")) ? "#0072B2" : "#009E73")
  : (/alt[ao]|cr[ií]tic[ao]/i.test(String(nivel||"")) ? "#C2263C"
    : /m[eé]di[ao]|moderad[ao]/i.test(String(nivel||"")) ? "#D99311"
    : /baix[ao]/i.test(String(nivel||"")) ? "#0E8A9A" : "#1E7A5A");
const corPapel = (titular, paleta="padrao") => paleta==="daltonismo"
  ? (/jur[ií]dica|empresa|pj/i.test(String(titular||"")) ? "#CC79A7" : "#0072B2")
  : (/jur[ií]dica|empresa|pj/i.test(String(titular||"")) ? "#7B4FC4" : "#1B5FA8");

export async function criarGrafo(container, {estado, aoSelecionar, aoSobrevoar, aoMover}={}) {
  const modulo = await import("../vendor/cytoscape/cytoscape.esm.min.mjs");
  const cytoscape = modulo.default;
  const estilo = getComputedStyle(document.documentElement);
  const css = (nome, fallback) => estilo.getPropertyValue(nome).trim() || fallback;
  const corTexto = css("--ink", "#172033");
  const corFundo = css("--surface", "#ffffff");
  const corLinha = css("--line", "#dce2ea");
  const corBorda = css("--surface", "#ffffff");
  let corPor="status", focoCom="", paleta="padrao", rotulos=true;
  const cy = cytoscape({
    container,
    elements: [],
    minZoom:0.35, maxZoom:3,
    wheelSensitivity:0.18,
    selectionType:"single",
    style:[
      {selector:"node",style:{
        "background-color":"data(cor)","border-width":2,"border-color":corBorda,
        "label":rotulos?"data(rotulo)":"","color":"#ffffff","font-size":9,
        "font-weight":700,"text-valign":"center","text-halign":"center",
        "width":"data(tamanho)","height":"data(tamanho)","shape":"data(forma)",
        "text-outline-width":1,"text-outline-color":"data(cor)","text-wrap":"none"
      }},
      {selector:"node:active",style:{"overlay-opacity":0.12,"overlay-color":corTexto}},
      {selector:"edge",style:{
        "width":"data(largura)","line-color":"data(cor)","target-arrow-color":"data(cor)",
        "target-arrow-shape":"triangle","source-arrow-shape":"none",
        "curve-style":"unbundled-bezier","control-point-distances":"data(curva)",
        "control-point-weights":0.5,"arrow-scale":0.85,
        "line-style":"data(estilo)","opacity":"data(opacidade)"
      }},
      {selector:".apagado",style:{"opacity":0.13}},
      {selector:":selected",style:{"border-width":4,"border-color":"#22A06B"}}
    ],
    layout:{name:"preset",fit:true,padding:40}
  });
  container.cy = cy;

  function corNo(n) {
    if(n.simulada) return paleta==="daltonismo" ? "#009E73" : "#1E7A5A";
    if(corPor==="com") return CORES[paleta][(Math.max(1,n.com)-1)%CORES[paleta].length];
    if(corPor==="risco"){
      const r=(estado.dados.risco?.contas||[]).find(x=>x.conta===n.conta);
      return corRisco(r?.nivel,paleta);
    }
    if(corPor==="papel") return corPapel(n.titular,paleta);
    return corStatus(n.status,paleta);
  }
  // Todas as contas usam círculos; comunidade, risco e titular são distinguidos por cor e legenda.
  function formaNo() { return "ellipse"; }
  function elementos() {
    const d=estado.dados;
    const simuladas=new Set(d.transacoes.filter(t=>t.simulada).map(t=>t.de+">"+t.para));
    const nos=d.contas.map(c=>({
      group:"nodes",
      data:{
        id:String(c.id), conta:String(c.id), rotulo:rotulos?String(c.id):"",
        grau:c.degree, score:c.score, status:c.status, com:c.com, titular:c.titular,
        entrada:c.entrada, saida:c.saida, flow:c.flow, betw:c.betw, close:c.close,
        cor:corNo(c), forma:formaNo(c), tamanho:Math.max(22,Math.min(42,18+(c.degree||0)*1.4)),
      },
      position:{x:posicaoInicial(c,d),y:posicaoInicialY(c,d)}
    }));
    const pares=new Set(d.rede.arestas.map(a=>a.de+">"+a.para));
    const arestas=d.rede.arestas.map((a,i)=>{
      const sim=simuladas.has(a.de+">"+a.para);
      const reversa=pares.has(a.para+">"+a.de);
      const curva=reversa?30:0;
      const status=[estado.porId[a.de]?.status,estado.porId[a.para]?.status];
      const cor=sim?"#1E7A5A":status.includes("Alta relevância")?"#C2263C":status.includes("Em análise")?"#D99311":corLinha;
      const maxValor=Math.max(1,...d.rede.arestas.map(e=>e.valor_total||0));
      const op=focoCom && String(estado.porId[a.de]?.com)!==focoCom && String(estado.porId[a.para]?.com)!==focoCom ? 0.12 : 0.82;
      return {group:"edges",data:{id:"ligacao-"+i,source:String(a.de),target:String(a.para),
        cor,curva,largura:1+Math.min(3.2,3.2*(a.valor_total||0)/maxValor),
        estilo:sim?"dashed":"solid",opacidade:op,quantidade:a.quantidade,valor:a.valor_total,simulada:sim}};
    });
    return [...nos,...arestas];
  }
  function posicaoInicial(c,d) {
    const p=container._nexoPosicoes?.[c.id]; if(p) return p.x;
    const total=Math.max(1,d.comunidades.length), ang=((c.com-1)/total)*Math.PI*2;
    return 500+Math.cos(ang)*230+Math.cos((c.ranking||1)*2.399)*45;
  }
  function posicaoInicialY(c,d) {
    const p=container._nexoPosicoes?.[c.id]; if(p) return p.y;
    const total=Math.max(1,d.comunidades.length), ang=((c.com-1)/total)*Math.PI*2;
    return 310+Math.sin(ang)*180+Math.sin((c.ranking||1)*2.399)*45;
  }
  function guardarPosicoes() {
    const p=container._nexoPosicoes ||= {};
    cy.nodes().forEach(n=>{const q=n.position();p[n.id()]={x:q.x,y:q.y};});
    aoMover?.(p);
  }
  function aplicarVisual() {
    cy.nodes().forEach(n=>{
      const d=n.data(), cor=corNo(d);
      n.style({"background-color":cor,"text-outline-color":cor,"shape":formaNo(d),"label":rotulos?String(d.conta):""});
      const foco=!focoCom || String(d.com)===String(focoCom);
      n.toggleClass("apagado",!foco);
    });
    cy.edges().forEach(e=>{
      const d=e.data(), foco=!focoCom || String(cy.getElementById(d.source).data("com"))===String(focoCom)
        || String(cy.getElementById(d.target).data("com"))===String(focoCom);
      e.style("opacity",foco?d.opacidade:0.12);
    });
  }
  function atualizar() {
    if(!estado.dados) return;
    cy.elements().remove();
    cy.add(elementos());
    aplicarVisual();
    cy.layout({name:"cose",animate:true,animationDuration:550,fit:true,padding:48,
      nodeRepulsion:8500,idealEdgeLength:105,edgeElasticity:90,gravity:0.22,
      numIter:450,randomize:false,componentSpacing:95}).run();
  }
  function desenharMinimapa() {
    const canvas=container.parentElement?.querySelector("#minimapa canvas");
    if(!canvas) return;
    const ctx=canvas.getContext("2d"); if(!ctx) return;
    const w=canvas.width,h=canvas.height,ns=cy.nodes();
    ctx.clearRect(0,0,w,h);ctx.fillStyle=corFundo;ctx.fillRect(0,0,w,h);
    if(!ns.length)return;
    const xs=ns.map(n=>n.position("x")),ys=ns.map(n=>n.position("y"));
    const minX=Math.min(...xs),maxX=Math.max(...xs),minY=Math.min(...ys),maxY=Math.max(...ys);
    const sx=x=>8+(x-minX)/Math.max(1,maxX-minX)*(w-16),sy=y=>8+(y-minY)/Math.max(1,maxY-minY)*(h-16);
    ctx.strokeStyle=corLinha;ctx.lineWidth=1;
    cy.edges().forEach(e=>{const a=e.source().position(),b=e.target().position();ctx.beginPath();ctx.moveTo(sx(a.x),sy(a.y));ctx.lineTo(sx(b.x),sy(b.y));ctx.stroke();});
    ns.forEach(n=>{const p=n.position();ctx.beginPath();ctx.arc(sx(p.x),sy(p.y),2.8,0,Math.PI*2);ctx.fillStyle=n.style("background-color");ctx.fill();});
  }
  cy.on("tap","node",evt=>{
    const no=evt.target;
    cy.nodes().unselect();
    no.select();
    aoSelecionar?.(no.data("conta"));
  });
  cy.on("mouseover","node",evt=>aoSobrevoar?.(evt.target.data(),evt.originalEvent));
  cy.on("mouseout","node",()=>aoSobrevoar?.(null));
  cy.on("dragfree","node",guardarPosicoes);
  cy.on("layoutstop",()=>{guardarPosicoes();desenharMinimapa();});
  cy.on("pan zoom",desenharMinimapa);
  function configurar(opcoes={}) {
    if("corPor" in opcoes) corPor=opcoes.corPor;
    if("focoCom" in opcoes) focoCom=opcoes.focoCom;
    if("paleta" in opcoes) paleta=opcoes.paleta;
    if("rotulos" in opcoes) rotulos=!!opcoes.rotulos;
    aplicarVisual();
  }
  return {
    cy, atualizar, configurar,
    ajustar:()=>cy.fit(undefined,45),
    aproximar:()=>cy.zoom({level:Math.min(cy.zoom()*1.2,3),renderedPosition:{x:cy.width()/2,y:cy.height()/2}}),
    afastar:()=>cy.zoom({level:Math.max(cy.zoom()/1.2,0.35),renderedPosition:{x:cy.width()/2,y:cy.height()/2}}),
    focar:id=>{const no=cy.getElementById(String(id));if(no.length){cy.animate({center:{eles:no},zoom:Math.max(cy.zoom(),1.25)},{duration:350});no.select();}},
    destruir:()=>cy.destroy()
  };
}
