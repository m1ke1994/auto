const STYLE_ID='tn-mobile-navigation-runtime-style';
const MOBILE_QUERY='(max-width:1024px)';
const STYLE_TEXT=[
'@media(max-width:1024px){',
'header[data-tn-header]{min-width:0;max-width:100%;box-sizing:border-box;flex-wrap:wrap}',
'header[data-tn-header]>*,header[data-tn-header] nav[data-tn-mobile-nav]>*{min-width:0;max-width:100%;box-sizing:border-box}',
'header[data-tn-header] button[data-tn-menu-toggle]{display:inline-flex!important;position:relative;z-index:10001;align-items:center;justify-content:center;min-width:44px;min-height:42px;margin-inline-start:auto;padding:8px 14px;border:1px solid color-mix(in srgb,currentColor 24%,transparent);border-radius:999px;background:transparent;color:inherit;font:inherit;line-height:1;cursor:pointer}',
'header[data-tn-header] nav[data-tn-mobile-nav]{position:absolute!important;top:calc(100% + 8px)!important;left:0!important;right:0!important;z-index:10000!important;display:none!important;flex-direction:column!important;align-items:stretch!important;gap:4px!important;max-height:min(72svh,520px)!important;overflow-y:auto!important;overscroll-behavior:contain;padding:12px!important;border:1px solid color-mix(in srgb,currentColor 18%,transparent)!important;border-radius:16px!important;background:var(--tn-menu-surface,var(--header-bg,Canvas))!important;color:var(--tn-menu-text,CanvasText)!important;box-shadow:0 16px 40px rgb(0 0 0 / .2)!important;backdrop-filter:blur(16px);visibility:hidden!important;opacity:0!important;pointer-events:none!important}',
'header[data-tn-header] nav[data-tn-mobile-nav]>ul,header[data-tn-header] nav[data-tn-mobile-nav]>ol,header[data-tn-header] nav[data-tn-mobile-nav]>div{display:flex!important;flex-direction:column!important;align-items:stretch!important;width:100%!important;gap:4px!important}',
'header[data-tn-header][data-tn-menu-open="true"] nav[data-tn-mobile-nav]{display:flex!important;visibility:visible!important;opacity:1!important;pointer-events:auto!important}',
'header[data-tn-header] nav[data-tn-mobile-nav] a[href]{display:flex!important;align-items:center;min-height:44px;max-width:100%;padding:10px 12px;border-radius:10px;color:inherit;text-decoration:none;overflow-wrap:anywhere;visibility:visible!important;opacity:1!important;pointer-events:auto!important}',
'header[data-tn-header] nav[data-tn-mobile-nav] a[href]:hover,header[data-tn-header] nav[data-tn-mobile-nav] a[href]:focus-visible{background:color-mix(in srgb,currentColor 10%,transparent)}',
'}','@media(min-width:1025px){header[data-tn-header] button[data-tn-menu-toggle]{display:none!important}}'
].join('\n');
function ensureStyle(){if(document.getElementById(STYLE_ID))return;const s=document.createElement('style');s.id=STYLE_ID;s.textContent=STYLE_TEXT;(document.head||document.documentElement).append(s);}
function attr(el,key,value){if(el&&el.getAttribute(key)!==value)el.setAttribute(key,value);}
export function installMobileNavigation(){
 if(typeof document==='undefined'||typeof window==='undefined')return()=>{};ensureStyle();
 let header=null,nav=null,toggle=null,handler=null,opened=false;
 function setOpen(value){opened=Boolean(value);if(!header||!nav||!toggle)return;header.dataset.tnMenuOpen=String(opened);attr(toggle,'aria-controls',nav.id);attr(toggle,'aria-expanded',String(opened));attr(toggle,'aria-label',opened?'Закрыть меню':'Открыть меню');if(window.matchMedia(MOBILE_QUERY).matches)attr(nav,'aria-hidden',String(!opened));else nav.removeAttribute('aria-hidden');}
 function bind(){
  const h=document.querySelector('header[data-tn-header]'),n=h?.querySelector('nav');if(!h||!n)return;
  if(h!==header||n!==nav){if(toggle&&handler)toggle.removeEventListener('click',handler,true);header=h;nav=n;toggle=null;handler=null;opened=false;}
  if(!nav.id||document.getElementById(nav.id)!==nav){let id='tn-mobile-navigation',i=2;while(document.getElementById(id)&&document.getElementById(id)!==nav)id='tn-mobile-navigation-'+i++;nav.id=id;}
  nav.dataset.tnMobileNav='true';if(!nav.hasAttribute('aria-label'))nav.setAttribute('aria-label','Основная навигация');
  const buttons=[...header.querySelectorAll('button[data-tn-menu-toggle]')];let next=buttons[0]||null;
  if(!next){next=document.createElement('button');next.type='button';next.dataset.tnMenuToggle='';next.textContent='Меню';(nav.parentElement||header).insertBefore(next,nav);}
  for(const duplicate of buttons.slice(1)){duplicate.removeAttribute('data-tn-menu-toggle');duplicate.setAttribute('aria-hidden','true');duplicate.tabIndex=-1;}
  if(toggle!==next){if(toggle&&handler)toggle.removeEventListener('click',handler,true);toggle=next;handler=e=>{e.preventDefault();e.stopImmediatePropagation();setOpen(!opened);};toggle.addEventListener('click',handler,true);}
  toggle.type='button';toggle.dataset.tnMenuRuntime='true';if(window.getComputedStyle(header).position==='static')header.style.position='relative';setOpen(opened);
 }
 function outside(e){if(!opened||!header)return;const t=e.target;if(t instanceof Element&&t.closest('header[data-tn-header] nav a[href]'))setOpen(false);else if(t instanceof Node&&!header.contains(t))setOpen(false);}
 function keydown(e){if(e.key==='Escape'&&opened){setOpen(false);toggle?.focus();}}
 function resize(){setOpen(false);}
 const observer=new MutationObserver(bind);observer.observe(document.documentElement,{subtree:true,childList:true,attributes:true,attributeFilter:['aria-expanded']});
 document.addEventListener('click',outside,true);document.addEventListener('keydown',keydown,true);window.addEventListener('resize',resize,{passive:true});bind();
 return()=>{observer.disconnect();document.removeEventListener('click',outside,true);document.removeEventListener('keydown',keydown,true);window.removeEventListener('resize',resize);if(toggle&&handler)toggle.removeEventListener('click',handler,true);if(header)delete header.dataset.tnMenuOpen;};
}
