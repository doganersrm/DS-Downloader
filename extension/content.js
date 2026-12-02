(()=>{
 if(globalThis.__dsCaptureInstalled)return;globalThis.__dsCaptureInstalled=true;
 const ext=/\.(zip|rar|7z|iso|img|exe|msi|msix|apk|pdf|mp4|mkv|webm|mp3|wav|tar|gz|bz2|xz|deb|rpm|dmg|bin|csv|xlsx|docx|pptx)(?:$|[?#])/i;
 const LABEL='DS ile indir';
 let current=null,enabled=true,timer;
 const host=document.createElement('div');host.style.cssText='position:fixed;z-index:2147483647;display:none;top:0;left:0';
 const shadow=host.attachShadow({mode:'closed'});
 // Constructable stylesheet: not blocked by a page's style-src CSP, unlike <style>.
 const css=`button{all:initial;display:inline-flex;align-items:center;gap:6px;box-sizing:border-box;border:1px solid #2f6683;border-radius:9px;background:#0d1523;color:#edf4fc;font:600 12px 'Segoe UI',system-ui,sans-serif;padding:6px 11px 6px 8px;cursor:pointer;box-shadow:0 4px 14px #0006;transition:background .12s,border-color .12s}
button:hover{background:#152236;border-color:#5be4ff}
button:disabled{cursor:default;opacity:.85}
.bolt{display:flex;align-items:center;justify-content:center;width:18px;height:18px;border-radius:5px;background:#5be4ff;color:#071725}
svg{width:12px;height:12px;fill:currentColor}
button[data-state=ok] .bolt{background:#65dca1}
button[data-state=bad] .bolt{background:#ff8791}`;
 try{const sheet=new CSSStyleSheet();sheet.replaceSync(css);shadow.adoptedStyleSheets=[sheet];}catch{const st=document.createElement('style');st.textContent=css;shadow.append(st);}
 const b=document.createElement('button');
 const bolt=document.createElement('span');bolt.className='bolt';
 bolt.innerHTML='<svg viewBox="0 0 24 24"><path d="M13 2 4 14h7l-1 8 9-12h-7z"/></svg>';
 const text=document.createElement('span');text.textContent=LABEL;
 b.append(bolt,text);shadow.append(b);document.documentElement.append(host);
 const setLabel=(t,state='')=>{text.textContent=t;b.dataset.state=state;};
 function hide(){host.style.display='none';current=null;}
 chrome.storage.local.get({overlay:true}).then(x=>{enabled=x.overlay;});chrome.storage.onChanged.addListener((c,a)=>{if(a==='local'&&c.overlay){enabled=c.overlay.newValue;if(!enabled)hide();}});
 document.addEventListener('mouseover',e=>{if(!enabled)return;const a=e.target.closest?.('a[href]');if(!a||!/^https?:/.test(a.href)||(!a.hasAttribute('download')&&!ext.test(a.href)))return;clearTimeout(timer);current=a.href;let r=a.getBoundingClientRect();host.style.left=Math.max(4,Math.min(innerWidth-140,r.right-120))+'px';host.style.top=Math.max(4,Math.min(innerHeight-38,r.bottom+2))+'px';host.style.display='block';},true);
 document.addEventListener('mouseout',e=>{if(e.target.closest?.('a[href]'))timer=setTimeout(hide,650);},true);host.addEventListener('mouseenter',()=>clearTimeout(timer));host.addEventListener('mouseleave',()=>timer=setTimeout(hide,200));window.addEventListener('scroll',hide,true);
 for(const type of ['pointerdown','pointerup','mousedown','mouseup','dblclick'])b.addEventListener(type,e=>e.stopImmediatePropagation());
 b.addEventListener('click',async e=>{e.preventDefault();e.stopImmediatePropagation();if(!e.isTrusted||!current||b.disabled)return;const url=current;b.disabled=true;setLabel('Aktarılıyor…');try{const r=await chrome.runtime.sendMessage({type:'download',url});if(r?.duplicate)setLabel('Zaten mevcut','bad');else if(r?.ok)setLabel('Eklendi','ok');else setLabel('Aktarılamadı','bad');b.title=r?.error||'';}catch{setLabel('Aktarılamadı','bad');}setTimeout(()=>{b.disabled=false;setLabel(LABEL);hide();},1300);});
})();
