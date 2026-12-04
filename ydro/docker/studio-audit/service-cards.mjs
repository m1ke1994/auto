// Browser callbacks: a semantic offering can live in any named business section.
export function offeringSectionIds(nodes) {
  return [...new Set(nodes.filter(e=>/^[a-z][a-z0-9-]{0,47}$/.test(e.id)&&
    e.getAttribute('data-tn-section')===e.id&&e.querySelector('[data-tn-service]')).map(e=>e.id))];
}

export function inspectSection(e,id) {
  const visible=x=>{
    if(!x||!x.getClientRects().length)return false;
    for(let n=x;n;n=n.parentElement){
      const s=getComputedStyle(n);
      if(s.display==='none'||s.visibility==='hidden'||Number(s.opacity)<.05)return false;
    }
    const r=x.getBoundingClientRect();
    return r.width>0&&r.height>0;
  };
  const text=x=>(x?.innerText||'').trim();
  const heading=[...e.querySelectorAll(id==='home'?'h1':'h2,h3')].find(x=>visible(x)&&text(x).length>=3);
  const cards=[...e.querySelectorAll('[data-tn-service]')].filter(x=>
    x.closest('section[data-tn-section]')===e&&!x.querySelector('[data-tn-service]')&&
    visible(x)&&text(x).length>=30&&[...x.querySelectorAll('h2,h3,h4')].some(h=>visible(h)&&text(h).length>=3));
  const cardTexts=[...new Set(cards.map(x=>text(x).replace(/\s+/g,' ')))];
  const cta=[...e.querySelectorAll('a[href="#contacts"],a[href="#services"]')].some(x=>visible(x)&&text(x).length>=2);
  const rect=e.getBoundingClientRect();
  const contentNodes=[...e.querySelectorAll('h1,h2,h3,h4,p,li,a,button,[data-tn-service],img,canvas,svg')];
  const hiddenContent=contentNodes.filter(node=>{
    const textValue=(node.innerText||node.getAttribute?.('alt')||'').trim();
    // Inactive carousel slides and story chapters are intentionally hidden;
    // they are audited by their own interaction probes below.
    const deferred=node.closest('[data-tn-slide],[data-tn-story-chapter],[aria-hidden="true"]');
    return textValue.length>=3&&!deferred&&!visible(node);
  }).slice(0,12).map(node=>({tag:node.tagName.toLowerCase(),text:(node.innerText||node.getAttribute?.('alt')||'').trim().slice(0,120),className:typeof node.className==='string'?node.className.slice(0,120):''}));
  const images=[...e.querySelectorAll('img')];
  const brokenImages=images.filter(image=>image.complete&&!image.naturalWidth).map(image=>image.currentSrc||image.src||'').slice(0,12);
  const visibleNodes=contentNodes.filter(visible);
  const visibleMedia=visibleNodes.filter(node=>['IMG','CANVAS','SVG'].includes(node.tagName)).length;
  const emptySpace=rect.height>=innerHeight*.85&&text(e).length<45&&visibleMedia===0&&visibleNodes.length<=2;
  const visualQuality={
    hiddenContent,
    brokenImages,
    visibleNodes:visibleNodes.length,
    visibleMedia,
    emptySpace,
    ok:hiddenContent.length===0&&brokenImages.length===0&&!emptySpace
  };
  return {id,exists:true,visible:visible(e),heading:!!heading,textLength:text(e).length,
    reachable:rect.bottom>0&&rect.top<innerHeight,
    distinctCards:cardTexts.length,cardTexts,cta,heroModel:!!e.querySelector('[data-tn-model]'),visualQuality};
}

export function distinctOfferingCount(rows) {
  return new Set(rows.flatMap(row=>row.cardTexts)).size;
}
