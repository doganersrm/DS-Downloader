// Background: stream playlists seen per tab become fallback sources for video requests.
const vm=require('node:vm'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const source=fs.readFileSync(path.join(__dirname,'../extension/background.js'),'utf8');
function setup(reply={ok:true,gid:'00000000000000aa'},local={},jar=[]){
  const sent=[],listeners={};const ev=n=>({addListener(f){(listeners[n]??=[]).push(f);}});
  const session={};
  const chrome={runtime:{getManifest:()=>({version:'5.8.0'}),reload(){},onInstalled:ev('i'),onMessage:ev('message'),onStartup:ev('s'),
    sendNativeMessage:async(h,m)=>{sent.push(JSON.parse(JSON.stringify(m)));await new Promise(r=>setTimeout(r,5));return reply;}},
    storage:{local:{get:async d=>({...d,...local}),set:async()=>{}},session:{get:async d=>{const k=Object.keys(d)[0];return {[k]:session[k]??d[k]};},set:async o=>Object.assign(session,o),remove:async k=>{delete session[k];}}},
    webRequest:{onBeforeRequest:ev('web')},cookies:{getAll:async q=>q.partitionKey?jar.filter(c=>c.partitioned&&q.url.includes(c.host)):jar.filter(c=>!c.partitioned&&q.url.includes(c.host))},contextMenus:{onClicked:ev('c')},notifications:{create:async()=>{}},
    downloads:{onCreated:ev('d'),onChanged:ev('dc')}};
  vm.runInContext(source,vm.createContext({chrome,URL,navigator:{userAgent:'Chrome'},setTimeout}));
  const web=d=>listeners.web[0](d);
  const message=(msg,sender)=>new Promise(res=>listeners.message[0](msg,sender,res));
  return {sent,web,message,session};
}
const tick=()=>new Promise(r=>setTimeout(r,20));
(async()=>{
  let t=setup();
  t.web({tabId:7,type:'xmlhttprequest',url:'https://cdn.example.com/v/master.m3u8?token=1'});
  t.web({tabId:7,type:'xmlhttprequest',url:'https://cdn.example.com/v/seg001.ts'});          // segments are ignored
  t.web({tabId:7,type:'other',url:'https://cdn.example.com/d/manifest.mpd'});
  t.web({tabId:8,type:'xmlhttprequest',url:'https://other.example.com/x.m3u8'});               // other tab
  await tick();
  let r=await t.message({type:'video',url:'https://site.example.com/watch/1',quality:'720',media:['https://site.example.com/direct.mp4','blob:x'],title:'Bir video'},{tab:{id:7}});
  assert.equal(r.ok,true);
  const {headers:h0,cookies:c0,...first}=t.sent[0];assert.deepEqual(h0,{'User-Agent':'Chrome','Referer':'https://site.example.com/watch/1'});assert.deepEqual(c0,[]);
  assert.deepEqual(first,{op:'video',url:'https://site.example.com/watch/1',quality:'720',title:'Bir video',
    media:['https://site.example.com/direct.mp4','https://cdn.example.com/d/manifest.mpd','https://cdn.example.com/v/master.m3u8?token=1']});
  // New page in the tab forgets old streams.
  t.web({tabId:7,type:'main_frame',url:'https://site.example.com/watch/2'});await tick();
  await t.message({type:'video',url:'https://site.example.com/watch/2'},{tab:{id:7}});
  assert.deepEqual(t.sent[1].media,[]);assert.equal(t.sent[1].quality,'best');
  // Popup requests carry the tab id themselves; same video twice at once is refused.
  t.web({tabId:9,type:'media',url:'https://cdn.example.com/p.m3u8'});await tick();
  const [a,b]=await Promise.all([t.message({type:'video',url:'https://www.youtube.com/watch?v=abc',tabId:9},{}),t.message({type:'video',url:'https://www.youtube.com/watch?v=abc',tabId:9},{})]);
  assert.equal(a.ok,true);assert.equal(b.duplicate,true);assert.deepEqual(t.sent[2].media,['https://cdn.example.com/p.m3u8']);
  // Non-http pages are refused before reaching the app.
  r=await t.message({type:'video',url:'chrome://settings'},{tab:{id:1}});assert.equal(r.ok,false);assert.equal(t.sent.length,3);
  // Unknown quality falls back to best.
  await t.message({type:'video',url:'https://site.example.com/w/3',quality:'4k'},{tab:{id:1}});assert.equal(t.sent[3].quality,'best');
  // Embedded player (iframe): YouTube embed becomes the watch address; the embedding page is the last fallback.
  t=setup();
  await t.message({type:'video',url:'https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ?autoplay=1'},{frameId:4,tab:{id:3,url:'https://news.example.com/story'}});
  assert.equal(t.sent[0].url,'https://www.youtube.com/watch?v=dQw4w9WgXcQ');assert.deepEqual(t.sent[0].media,['https://news.example.com/story']);
  await t.message({type:'video',url:'https://player.vimeo.com/video/123'},{frameId:2,tab:{id:3,url:'https://blog.example.com/p'}});
  assert.equal(t.sent[1].url,'https://player.vimeo.com/video/123');assert.deepEqual(t.sent[1].media,['https://blog.example.com/p']);
  // Top-level request: no parent fallback. Popup: embedded frames come first among the extra sources.
  await t.message({type:'video',url:'https://site.example.com/a'},{frameId:0,tab:{id:3,url:'https://site.example.com/a'}});assert.deepEqual(t.sent[2].media,[]);
  await t.message({type:'video',url:'https://news.example.com/story',tabId:3,frames:['https://www.youtube.com/embed/abcdefghijk']},{});
  assert.deepEqual(t.sent[3].media,['https://www.youtube.com/watch?v=abcdefghijk']);
  // Embedded player: Referer is the embedding page (what the browser sends).
  assert.equal(t.sent[0].headers.Referer,'https://news.example.com/story');assert.equal(t.sent[2].headers.Referer,'https://site.example.com/a');
  // Cookies: on by default, only for the video's own sites (page, player, media), partitioned ones included.
  const jar=[
    {host:'video.example.com',name:'sid',value:'abc',domain:'.video.example.com',path:'/',secure:true,httpOnly:true,hostOnly:false,session:false,expirationDate:1999999999.7},
    {host:'video.example.com',name:'pref',value:'1',domain:'video.example.com',path:'/',secure:false,httpOnly:false,hostOnly:true,session:true},
    {host:'cdn.example.com',name:'tok',value:'t',domain:'cdn.example.com',path:'/',secure:true,httpOnly:false,hostOnly:true,session:true,partitioned:true},
    {host:'bank.example.org',name:'bank',value:'SECRET',domain:'bank.example.org',path:'/',secure:true,httpOnly:true,hostOnly:true,session:true}];
  t=setup(undefined,{},jar);
  await t.message({type:'video',url:'https://video.example.com/w/9',media:['https://cdn.example.com/a.mp4']},{frameId:0,tab:{id:5,url:'https://video.example.com/w/9'}});
  const sentCookies=t.sent[0].cookies.map(c=>c.name).sort();assert.deepEqual(sentCookies,['pref','sid','tok']);
  assert.ok(!JSON.stringify(t.sent[0]).includes('SECRET'));
  assert.deepEqual(t.sent[0].cookies.find(c=>c.name==='sid'),{name:'sid',value:'abc',domain:'.video.example.com',path:'/',secure:true,httpOnly:true,hostOnly:false,expires:1999999999});
  assert.equal(t.sent[0].cookies.find(c=>c.name==='pref').expires,0);
  // Turned off in the popup: no cookies at all, headers still sent.
  t=setup(undefined,{sendCookies:false},jar);
  await t.message({type:'video',url:'https://video.example.com/w/9'},{tab:{id:5,url:'https://video.example.com/w/9'}});
  assert.equal(t.sent[0].cookies,undefined);assert.equal(t.sent[0].headers['User-Agent'],'Chrome');
  // Size bound: capped (200) so the native message stays bounded.
  t=setup(undefined,{},Array.from({length:400},(_,i)=>({host:'big.example.com',name:'c'+i,value:'v',domain:'big.example.com',path:'/',secure:false,httpOnly:false,hostOnly:true,session:true})));
  await t.message({type:'video',url:'https://big.example.com/v'},{tab:{id:6,url:'https://big.example.com/v'}});assert.equal(t.sent[0].cookies.length,200);
  console.log('12 extension video request checks passed');
})().catch(e=>{console.error(e);process.exit(1)});
