// Self-reload after an app update: once per version, never mid-takeover.
const vm=require('node:vm'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const source=fs.readFileSync(path.join(__dirname,'../extension/background.js'),'utf8');
function setup(appVersion,store={}){
  const log=[];const ev=()=>({addListener(){}});
  const item={id:1,url:'https://example.com/a.zip',state:'in_progress',danger:'safe',totalBytes:10000000,mime:'application/zip',paused:false};
  const chrome={runtime:{getManifest:()=>({version:'5.7.0'}),reload:()=>log.push('reload'),onInstalled:ev(),onMessage:ev(),onStartup:ev(),
    sendNativeMessage:async(h,m)=>{log.push(m.op);return{ok:true,gid:'0000000000000001',version:appVersion};}},
    storage:{local:{get:async d=>({auto:true,minMB:0,...d,...store}),set:async o=>Object.assign(store,o)}},
    contextMenus:{onClicked:ev()},notifications:{create:async()=>{}},
    downloads:{onCreated:ev(),onChanged:ev(),pause:async()=>{log.push('pause');item.paused=true;},search:async()=>[item],cancel:async()=>{log.push('cancel');item.state='interrupted';},resume:async()=>{}}};
  const ctx=vm.createContext({chrome,URL,navigator:{userAgent:'Chrome'}});vm.runInContext(source,ctx);
  const tick=()=>new Promise(r=>setTimeout(r,20));
  return {log,store,run:code=>vm.runInContext(code,ctx),item,tick};
}
(async()=>{
  // Newer app: reload only after the whole takeover (stage+cancel+commit) is done.
  let t=setup('5.8.0');await t.run('takeover('+JSON.stringify(t.item)+')');await t.tick();
  assert.deepEqual(t.log,['pause','stage','cancel','commit','reload']);assert.equal(t.store.reloadedFor,'5.8.0');
  // Same app version as extension, or older: no reload.
  t=setup('5.7.0');await t.run('manual("https://example.com/b.iso")');await t.tick();assert.deepEqual(t.log,['add']);
  t=setup('5.6.0');await t.run('manual("https://example.com/b.iso")');await t.tick();assert.deepEqual(t.log,['add']);
  // Already reloaded for this version (files on disk were not updated): no reload loop.
  t=setup('5.8.0',{reloadedFor:'5.8.0'});await t.run('manual("https://example.com/b.iso")');await t.tick();assert.deepEqual(t.log,['add']);
  // Version compare is numeric, not text.
  t=setup('5.10.0');assert.equal(t.run('newer("5.10.0","5.9.9")'),true);assert.equal(t.run('newer("5.7","5.7.0")'),false);
  console.log('5 extension self-reload checks passed');
})().catch(e=>{console.error(e);process.exit(1)});
