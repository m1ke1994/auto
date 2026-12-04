const STYLE_ID='tn-mobile-navigation-runtime-style';
const MOBILE_QUERY='(max-width:1366px)';
const STYLE_TEXT=[
'@media(max-width:1366px){',
'header[data-tn-header]{min-width:0;max-width:100%;box-sizing:border-box;flex-wrap:wrap;overflow:visible!important;z-index:10000!important}',
'header[data-tn-header]>*,header[data-tn-header] nav[data-tn-mobile-nav]>*{min-width:0;max-width:100%;box-sizing:border-box}',
'header[data-tn-header] button[data-tn-menu-toggle]{display:inline-flex!important;visibility:visible!important;opacity:1!important;pointer-events:auto!important;position:relative;z-index:10001;align-items:center;justify-content:center;flex:none;min-width:44px;min-height:44px;margin-inline-start:auto;padding:8px 12px;border:1px solid color-mix(in srgb,currentColor 24%,transparent);border-radius:999px;background:transparent;color:inherit;font:inherit;line-height:1;cursor:pointer}',
'header[data-tn-header] button[data-tn-menu-toggle] .tn-menu-icon{display:block!important;position:relative;width:24px;height:20px;flex:none;pointer-events:none}',
'header[data-tn-header] .tn-menu-icon>i{display:block!important;position:absolute;left:1px;width:22px;height:2px;background:currentColor;border-radius:2px;transition:transform 240ms ease,opacity 180ms ease;transform-origin:center}',
'header[data-tn-header] .tn-menu-icon>i:nth-child(1){top:3px}header[data-tn-header] .tn-menu-icon>i:nth-child(2){top:9px}header[data-tn-header] .tn-menu-icon>i:nth-child(3){top:15px}',
'header[data-tn-header][data-tn-menu-open="true"] .tn-menu-icon>i:nth-child(1){transform:translateY(6px) rotate(45deg)}header[data-tn-header][data-tn-menu-open="true"] .tn-menu-icon>i:nth-child(2){opacity:0}header[data-tn-header][data-tn-menu-open="true"] .tn-menu-icon>i:nth-child(3){transform:translateY(-6px) rotate(-45deg)}',
'header[data-tn-header] nav[data-tn-mobile-nav]{box-sizing:border-box!important;width:auto!important;min-width:0!important;max-width:100%!important;position:absolute!important;top:calc(100% + 8px)!important;left:0!important;right:0!important;z-index:10000!important;display:flex!important;flex-direction:column!important;align-items:stretch!important;gap:4px!important;max-height:min(520px,max(72px,calc(100dvh - var(--tn-menu-top,80px) - 12px)))!important;overflow-y:auto!important;overscroll-behavior:contain;padding:12px!important;border:1px solid color-mix(in srgb,currentColor 18%,transparent)!important;border-radius:16px!important;background:var(--tn-menu-surface,var(--header-bg,Canvas))!important;color:var(--tn-menu-text,CanvasText)!important;box-shadow:0 16px 40px rgb(0 0 0 / .2)!important;backdrop-filter:blur(16px);visibility:hidden!important;opacity:0!important;transform:translateY(-10px) scale(.985)!important;transform-origin:top center;pointer-events:none!important;transition:opacity 240ms ease,transform 260ms cubic-bezier(.2,.8,.2,1),visibility 0s linear 260ms!important}',
'header[data-tn-header] nav[data-tn-mobile-nav]>ul,header[data-tn-header] nav[data-tn-mobile-nav]>ol,header[data-tn-header] nav[data-tn-mobile-nav]>div{display:flex!important;flex-direction:column!important;align-items:stretch!important;width:100%!important;gap:4px!important}',
'header[data-tn-header][data-tn-menu-open="true"] nav[data-tn-mobile-nav]{visibility:visible!important;opacity:1!important;transform:none!important;pointer-events:auto!important;transition-delay:0s!important}',
'header[data-tn-header] nav[data-tn-mobile-nav] a[href]{display:flex!important;align-items:center;min-height:44px;max-width:100%;padding:10px 12px;border-radius:10px;color:inherit;text-decoration:none;overflow-wrap:anywhere;visibility:inherit!important;opacity:0!important;transform:translateY(-6px)!important;pointer-events:inherit!important;transition:opacity 180ms ease,transform 200ms ease!important}',
'header[data-tn-header][data-tn-menu-open="true"] nav[data-tn-mobile-nav] a[href]{opacity:1!important;transform:none!important;transition-delay:calc(min(var(--tn-link-order,0),5)*18ms)!important}',
'header[data-tn-header] nav[data-tn-mobile-nav] a[href]:hover,header[data-tn-header] nav[data-tn-mobile-nav] a[href]:focus-visible{background:color-mix(in srgb,currentColor 10%,transparent)}',
'}','@media(min-width:1367px){header[data-tn-header] button[data-tn-menu-toggle]{display:none!important}}',
'@media(max-width:1366px) and (prefers-reduced-motion:reduce){header[data-tn-header] nav[data-tn-mobile-nav],header[data-tn-header] nav[data-tn-mobile-nav] a[href],header[data-tn-header] .tn-menu-icon>i{transition:none!important}}'
].join('\n');
function ensureStyle(){if(document.getElementById(STYLE_ID))return;const s=document.createElement('style');s.id=STYLE_ID;s.textContent=STYLE_TEXT;(document.head||document.documentElement).append(s);}
function attr(el,key,value){if(el&&el.getAttribute(key)!==value)el.setAttribute(key,value);}
export function installMobileNavigation(){
 if(typeof document==='undefined'||typeof window==='undefined')return()=>{};ensureStyle();
 const media=window.matchMedia(MOBILE_QUERY);
 let header=null,nav=null,toggle=null,handler=null,opened=false,lastWidth=window.innerWidth;
 function setOpen(value){
  opened=Boolean(value)&&media.matches;if(!header||!nav||!toggle)return;
  header.dataset.tnMenuOpen=String(opened);attr(toggle,'aria-controls',nav.id);attr(toggle,'aria-expanded',String(opened));attr(toggle,'aria-label',opened?'Закрыть меню':'Открыть меню');
  if(media.matches){attr(nav,'aria-hidden',String(!opened));nav.toggleAttribute('inert',!opened);
   if(opened)nav.style.setProperty('--tn-menu-top',Math.max(0,header.getBoundingClientRect().bottom+8)+'px');
  }else{nav.removeAttribute('aria-hidden');nav.removeAttribute('inert');}
 }
 function bind(){
  const h=document.querySelector('header[data-tn-header]'),n=h?.querySelector('nav');if(!h||!n)return;
  if(h!==header||n!==nav){if(toggle&&handler)toggle.removeEventListener('click',handler,true);header=h;nav=n;toggle=null;handler=null;opened=false;}
  if(!nav.id||document.getElementById(nav.id)!==nav){let id='tn-mobile-navigation',i=2;while(document.getElementById(id)&&document.getElementById(id)!==nav)id='tn-mobile-navigation-'+i++;nav.id=id;}
  nav.dataset.tnMobileNav='true';if(!nav.hasAttribute('aria-label'))nav.setAttribute('aria-label','Основная навигация');
  const buttons=[...header.querySelectorAll('button[data-tn-menu-toggle]')];let next=buttons[0]||null;
  if(!next){next=document.createElement('button');next.type='button';next.dataset.tnMenuToggle='';(nav.parentElement||header).insertBefore(next,nav);}
  for(const duplicate of buttons.slice(1)){duplicate.removeAttribute('data-tn-menu-toggle');duplicate.setAttribute('aria-hidden','true');duplicate.tabIndex=-1;duplicate.style.setProperty('display','none','important');}
  if(toggle!==next){if(toggle&&handler)toggle.removeEventListener('click',handler,true);toggle=next;handler=e=>{e.preventDefault();e.stopImmediatePropagation();setOpen(!opened);};toggle.addEventListener('click',handler,true);}
  if(!toggle.querySelector('.tn-menu-icon')){const icon=document.createElement('span');icon.className='tn-menu-icon';icon.setAttribute('aria-hidden','true');for(let i=0;i<3;i++)icon.append(document.createElement('i'));toggle.replaceChildren(icon);}
  [...nav.querySelectorAll('a[href]')].forEach((a,i)=>a.style.setProperty('--tn-link-order',String(i)));
  toggle.type='button';toggle.dataset.tnMenuRuntime='2';if(window.getComputedStyle(header).position==='static')header.style.position='relative';setOpen(opened);
 }
 function outside(e){if(!opened||!header)return;const t=e.target;if(t instanceof Element&&t.closest('header[data-tn-header] nav a[href]')){setOpen(false);toggle?.focus({preventScroll:true});}else if(t instanceof Node&&!header.contains(t))setOpen(false);}
 function keydown(e){if(e.key==='Escape'&&opened){setOpen(false);toggle?.focus();}}
 function resize(){if(lastWidth!==window.innerWidth){lastWidth=window.innerWidth;setOpen(false);}else if(opened&&header&&nav)nav.style.setProperty('--tn-menu-top',Math.max(0,header.getBoundingClientRect().bottom+8)+'px');}
 const observer=new MutationObserver(bind);observer.observe(document.documentElement,{subtree:true,childList:true,attributes:true,attributeFilter:['aria-expanded']});
 document.addEventListener('click',outside,true);document.addEventListener('keydown',keydown,true);window.addEventListener('resize',resize,{passive:true});media.addEventListener('change',resize);bind();
 return()=>{observer.disconnect();document.removeEventListener('click',outside,true);document.removeEventListener('keydown',keydown,true);window.removeEventListener('resize',resize);media.removeEventListener('change',resize);if(toggle&&handler)toggle.removeEventListener('click',handler,true);if(header)delete header.dataset.tnMenuOpen;if(nav){nav.removeAttribute('inert');nav.removeAttribute('aria-hidden');}};
}
