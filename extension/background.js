const HOST='com.ds.downloader';
const DEFAULTS={auto:true,overlay:true,videoBar:true,sendCookies:true,minMB:0};
function eligible(s){try {const u=new URL(s);return ['https:','http:'].includes(u.protocol)&&!u.username&&!u.password;}catch{return false;}}
// After an app update the extension folder holds newer files; reload once to pick them up.
// Never reload while a takeover is in flight: the browser download would be left paused.
const MY_VERSION=chrome.runtime.getManifest?.().version||'0';
let inflight=0,reloadWanted=null;
function newer(a,b){const p=s=>String(s).split('.').map(n=>parseInt(n,10)||0);const x=p(a),y=p(b);for(let i=0;i<3;i++){if((x[i]||0)!==(y[i]||0))return (x[i]||0)>(y[i]||0);}return false;}
async function noteVersion(v){if(!v||!newer(v,MY_VERSION))return;const {reloadedFor}=await chrome.storage.local.get({reloadedFor:''});if(reloadedFor===v)return;reloadWanted=v;await maybeReload();}
async function maybeReload(){if(!reloadWanted||inflight>0)return;const v=reloadWanted;reloadWanted=null;await chrome.storage.local.set({reloadedFor:v});chrome.runtime.reload();}
async function native(msg){const response=await chrome.runtime.sendNativeMessage(HOST,msg);try{await noteVersion(response?.version);}catch{}if(!response?.ok&&!response?.duplicate)throw Error(response?.error||'Masaüstü uygulaması cevap vermedi.');return response;}
async function notify(text){try{await chrome.notifications.create({type:'basic',iconUrl:'icon.png',title:'DS Downloader',message:String(text).slice(0,250)});}catch{}}
async function report(text){try{await chrome.storage.local.set({lastCapture:String(text).slice(0,250)});}catch{}}
const manualInFlight=new Set();
function urlKey(url){const u=new URL(url);u.hash='';return u.href;}
async function manual(url){
 if(!eligible(url))throw Error('HTTP/HTTPS bağlantısı gerekli.');
 const key=urlKey(url);
 if(manualInFlight.has(key))return {ok:false,duplicate:true,error:'Bu bağlantı zaten aktarılıyor.'};
 manualInFlight.add(key);inflight++;
 try{
  const r=await native({op:'add',url});
  await report(r.duplicate?r.error:'Bağlantı kuyruğa eklendi.');
  if(r.duplicate)await notify(r.error);
  return r;
 }finally{manualInFlight.delete(key);inflight--;maybeReload().catch(()=>{});}
}
chrome.runtime.onInstalled.addListener(async()=>{await chrome.contextMenus.removeAll();chrome.contextMenus.create({id:'ds-download',title:'DS Downloader ile indir',contexts:['link']});});
chrome.contextMenus.onClicked.addListener(async(info)=>{if(info.menuItemId==='ds-download')try{await manual(info.linkUrl);}catch(e){await notify(e.message);}});
chrome.runtime.onMessage.addListener((msg,sender,reply)=>{if(msg?.type==='ping'){native({op:'ping',browser:msg.browser}).then(r=>reply(r)).catch(e=>reply({ok:false,error:e.message}));return true;}if(msg?.type==='video'){videoRequest(msg,sender).then(r=>reply(r)).catch(e=>reply({ok:false,error:e.message}));return true;}if(msg?.type!=='download')return false;manual(msg.url).then(r=>reply(r)).catch(e=>reply({ok:false,error:e.message}));return true;});
// Video: stream playlists (HLS .m3u8 / DASH .mpd) the page loaded are remembered per tab
// (session storage: survives service-worker restarts, cleared with the browser session).
// They are extra sources for yt-dlp when it cannot find the video on the page itself.
const STREAM=/\.(m3u8|mpd)(?:$|[?#])/i;
// Read-modify-write of the per-tab list is queued: a page often requests several playlists at once.
let streamQueue=Promise.resolve();
function queueStreams(task){streamQueue=streamQueue.then(task).catch(()=>{});return streamQueue;}
function rememberStream(tabId,url){if(tabId<0||!eligible(url)||!chrome.storage.session)return streamQueue;return queueStreams(async()=>{const key='streams:'+tabId;const o=await chrome.storage.session.get({[key]:[]});const list=[url,...o[key].filter(u=>u!==url)].slice(0,5);await chrome.storage.session.set({[key]:list});});}
chrome.webRequest?.onBeforeRequest.addListener(d=>{
 if(d.type==='main_frame'&&d.tabId>=0){if(chrome.storage.session)queueStreams(()=>chrome.storage.session.remove('streams:'+d.tabId));return;}
 if(STREAM.test(d.url))rememberStream(d.tabId,d.url).catch(()=>{});
},{urls:['http://*/*','https://*/*']});
const videoInFlight=new Set();
// Session cookies for the sites of this video only (page, player, media), sent when the user
// turned "Oturum çerezlerini gönder" on. Bounded to fit a native message.
async function collectCookies(urls){
 if(!chrome.cookies)return [];
 const out=new Map();let size=0;
 for(const url of [...new Set(urls)].slice(0,6)){
  let found=[];
  try{found=await chrome.cookies.getAll({url});}catch{}
  try{found=found.concat(await chrome.cookies.getAll({url,partitionKey:{}}));}catch{}   // partitioned (embedded players)
  for(const c of found){
   const key=c.domain+'|'+c.path+'|'+c.name;
   if(out.has(key)||c.value.length>8192||c.name.length>256)continue;
   size+=c.name.length+c.value.length+c.domain.length+c.path.length+60;
   if(out.size>=200||size>200000)return [...out.values()];
   out.set(key,{name:c.name,value:c.value,domain:c.domain,path:c.path,secure:c.secure,httpOnly:c.httpOnly,hostOnly:c.hostOnly,expires:c.session?0:Math.floor(c.expirationDate||0)});
  }
 }
 return [...out.values()];
}
// Embedded YouTube players (also youtube-nocookie) -> the normal watch address.
function canonicalVideo(url){
 try{const u=new URL(url);const host=u.hostname.replace(/^(www|m)\./,'');
  const m=u.pathname.match(/^\/embed\/([\w-]{6,})/);
  if(m&&(host==='youtube.com'||host==='youtube-nocookie.com'))return 'https://www.youtube.com/watch?v='+m[1];
 }catch{}
 return url;
}
async function videoRequest(msg,sender){
 if(!eligible(msg.url))throw Error('HTTP/HTTPS sayfası gerekli.');
 const url=canonicalVideo(msg.url);
 const quality=['best','1080','720','audio'].includes(msg.quality)?msg.quality:'best';
 let streams=[];const tabId=sender?.tab?.id??msg.tabId;
 if(tabId>=0&&chrome.storage.session){await streamQueue;const key='streams:'+tabId;streams=(await chrome.storage.session.get({[key]:[]}))[key];}
 // Extra sources, best first: embedded players found by the popup, the <video> file, playlists
 // the tab loaded, and the page that embeds the player (when the request came from an iframe).
 const frames=(Array.isArray(msg.frames)?msg.frames:[]).map(canonicalVideo);
 const parent=sender?.frameId>0&&sender?.tab?.url?[sender.tab.url]:[];
 const media=[...frames,...(Array.isArray(msg.media)?msg.media:[]),...streams,...parent].filter(u=>eligible(u)&&u!==url);
 const key=urlKey(url)+'#'+quality;
 if(videoInFlight.has(key))return {ok:false,duplicate:true,error:'Bu video zaten aktarılıyor.'};
 videoInFlight.add(key);inflight++;
 try{
  const sources=[...new Set(media)].slice(0,5);
  // Same identity as the browser: its User-Agent, and the page that shows the video as Referer.
  const page=eligible(sender?.tab?.url)?sender.tab.url:url;
  const headers={'User-Agent':navigator.userAgent,'Referer':page};
  const {sendCookies}=await chrome.storage.local.get({sendCookies:true});
  const cookies=sendCookies?await collectCookies([url,page,...sources]):undefined;
  const r=await native({op:'video',url,quality,media:sources,title:String(msg.title||'').slice(0,300),headers,...(cookies?{cookies}:{})});
  await report(r.duplicate?r.error:'Video kuyruğa eklendi.');
  if(r.duplicate)await notify(r.error);
  return r;
 }finally{videoInFlight.delete(key);inflight--;maybeReload().catch(()=>{});}
}
const attempted=new Set();
async function takeover(item){
 const cfg=await chrome.storage.local.get(DEFAULTS);
 const url=item.finalUrl||item.url;
 const min=Number(cfg.minMB)*1024*1024;
 if(!cfg.auto){await report('Otomatik yakalama kapalı.');return;}
 if(item.incognito||!eligible(url)||item.state!=='in_progress')return;
 if(item.danger!=='safe'){await report('Tarayıcının güvenlik kontrolü bekleniyor veya indirme engellendi.');return;}
 if(item.paused)return;
 // Unknown sizes and small files stay in the browser unless threshold is zero.
 if(min>0&&(!(item.totalBytes>0)||item.totalBytes<min)){await report('Dosya boyutu filtre sınırının altında veya henüz bilinmiyor.');return;}
 if(item.mime?.includes('text/html')||attempted.has(item.id))return;
 attempted.add(item.id);if(attempted.size>5000)attempted.delete(attempted.values().next().value);
 let paused=false,gid=null,cancelled=false;inflight++;
 try{
  await chrome.downloads.pause(item.id);paused=true;
  const [current]=await chrome.downloads.search({id:item.id});
  if(!current||current.state!=='in_progress'||!current.paused)throw Error('Tarayıcı indirmesi artık devralınamıyor.');
  const staged=await native({op:'stage',url:current.finalUrl||url,originalUrl:current.url||item.url||url,size:Math.max(0,current.totalBytes||0),mime:current.mime||'' });
  if(staged.duplicate){
   // An existing job is never committed or aborted by a duplicate request.
   if(staged.safe_to_cancel){await chrome.downloads.cancel(item.id);cancelled=true;}
   else{await chrome.downloads.resume(item.id);paused=false;}
   await report(staged.error);await notify(staged.error);return;
  }
  gid=staged.gid;
  const [latest]=await chrome.downloads.search({id:item.id});
  if(!latest||latest.state!=='in_progress'||!latest.paused)throw Error('Tarayıcı indirmesinin durumu değişti.');
  await chrome.downloads.cancel(item.id);cancelled=true;
  try{await native({op:'commit',gid});await report('İndirme DS Downloader tarafından devralındı.');}
  catch(e){await notify('Dosya DS Downloader kuyruğuna alındı. Gerekirse uygulamada Devam et seçeneğini kullanın.');}
 }catch(e){
  if(gid&&!cancelled){try{await native({op:'abort',gid});}catch{}}
  if(paused&&!cancelled){try{await chrome.downloads.resume(item.id);}catch{}}
  await report('Devralınamadı: '+e.message);await notify('Tarayıcı indirmesi korundu: '+e.message);
 }finally{inflight--;maybeReload().catch(()=>{});}
}
chrome.runtime.onStartup?.addListener(()=>{native({op:'ping',browser:navigator.userAgent.includes('Edg/')?'edge':'chrome'}).catch(()=>{});});
chrome.downloads.onCreated.addListener(item=>{takeover(item).catch(e=>notify(e.message));});
chrome.downloads.onChanged.addListener(async change=>{if(!change.totalBytes&&!change.finalUrl&&!change.danger&&!change.mime&&!change.filename)return;try{const [item]=await chrome.downloads.search({id:change.id});if(item)await takeover(item);}catch(e){await notify(e.message);}});
