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
  return {id,exists:true,visible:visible(e),heading:!!heading,textLength:text(e).length,
    reachable:rect.bottom>0&&rect.top<innerHeight,
    distinctCards:cardTexts.length,cardTexts,cta,heroModel:!!e.querySelector('[data-tn-model]')};
}

export function distinctOfferingCount(rows) {
  return new Set(rows.flatMap(row=>row.cardTexts)).size;
}
