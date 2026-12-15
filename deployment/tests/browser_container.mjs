// Browser integration through a local HTTP-to-HTTPS-scheme test proxy. This is
// not a substitute for browser TLS verification against a live hosted origin.
import fs from 'node:fs';
import path from 'node:path';
import net from 'node:net';
import http from 'node:http';
import {spawn,execFileSync} from 'node:child_process';
import {pathToFileURL} from 'node:url';
import crypto from 'node:crypto';
const root=process.cwd(),client=path.join(root,'client_demo');
fs.mkdirSync(path.join(root,'scratch'),{recursive:true});
const dir=fs.mkdtempSync(path.join(root,'scratch','d2-browser-'));
const data=path.join(dir,'data');fs.mkdirSync(data);
const name='fm-d2-browser-'+crypto.randomBytes(5).toString('hex');
const free=async()=>{const s=net.createServer();await new Promise(r=>s.listen(0,'127.0.0.1',r));const p=s.address().port;await new Promise(r=>s.close(r));return p};
const pp=await free(),front=`http://127.0.0.1:${pp}`,declared=`https://127.0.0.1:${pp}`,db=path.join(data,'browser.sqlite');
let proxy,started=false,peak=0,samples=0,timer,sampling=false;const timings={};
const docker=args=>execFileSync('docker',args,{encoding:'utf8',stdio:['ignore','pipe','pipe']}).trim();
function sample(){if(sampling)return;sampling=true;const p=spawn('docker',['stats','--no-stream','--format','{{.MemUsage}}',name],{windowsHide:true});let out='';p.stdout.on('data',x=>out+=x);p.on('close',()=>{const m=out.split('/')[0].trim().match(/^([\d.]+)\s*(GiB|MiB|KiB|B)$/);if(m){peak=Math.max(peak,Number(m[1])*({GiB:1024,MiB:1,KiB:1/1024,B:1/1048576}[m[2]]));samples++}sampling=false});p.on('error',()=>sampling=false)}
try{
 const begin=Date.now();docker(['run','-d','--name',name,'--memory=512m','--memory-swap=512m','--cpus=0.1','-p','127.0.0.1::10000',
  '--mount',`type=bind,source=${data},target=/var/data`,'-e','PORT=10000','-e','FRICTIONMAP_PRODUCT_ENV=production',
  '-e','FRICTIONMAP_PRODUCT_TLS_MODE=proxy','-e','FRICTIONMAP_PRODUCT_TRUSTED_PROXIES=172.17.0.1',
  '-e',`FRICTIONMAP_PRODUCT_FRONTEND_ORIGINS=${declared}`,'-e','FRICTIONMAP_PRODUCT_DB=/var/data/browser.sqlite',
  '-e','FRICTIONMAP_DB_MODE=persistent','-e','FRICTIONMAP_PERSISTENT_MOUNT=/var/data','-e','FRICTIONMAP_HOSTED_INFERENCE=1',
  'frictionmap-d2-local:verify']);started=true;
 const port=Number(docker(['port',name,'10000/tcp']).match(/:(\d+)$/)[1]);
 proxy=http.createServer((req,res)=>{const start=performance.now(),headers={...req.headers,'x-forwarded-proto':'https','x-forwarded-for':'127.0.0.1'};
  if(headers.origin===front)headers.origin=declared;
  const up=http.request({host:'127.0.0.1',port,path:req.url,method:req.method,headers},r=>{res.writeHead(r.statusCode,r.headers);r.pipe(res);r.on('end',()=>{let k=req.url.includes('/finalize')?'finalize_and_analytics':req.url.includes('/analytics/')?'dashboard':req.url.startsWith('/sdk/')?'sdk':req.url.startsWith('/api/')?'api':'page';(timings[k]??=[]).push(Math.round(performance.now()-start))})});up.on('error',()=>{if(!res.headersSent)res.writeHead(502);res.end()});req.pipe(up)});
 await new Promise(r=>proxy.listen(pp,'127.0.0.1',r));timer=setInterval(sample,2500);
 let ready=false;for(let i=0;i<240;i++){await new Promise(r=>setTimeout(r,1000));try{const x=await fetch(front+'/readyz',{signal:AbortSignal.timeout(2500)});if(x.ok){ready=true;break}}catch{}}
 if(!ready)throw Error('Container readiness timed out: '+docker(['logs',name]));
 console.log('BROWSER TEST READY',JSON.stringify({startupMs:Date.now()-begin,transport:'HTTP loopback proxy; HTTPS scheme and portal Origin simulated'}));
 let src=fs.readFileSync(path.join(client,'tests','integration.mjs'),'utf8');
 src=src.replace("from './responsive.mjs'",`from '${pathToFileURL(path.join(client,'tests','responsive.mjs')).href}'`);
 src=src.replace("const client=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..')",`const client=${JSON.stringify(client)}`);
 src=src.replace("FRICTIONMAP_PRODUCT_DB:path.join(temp,'product.sqlite')","FRICTIONMAP_PRODUCT_DB:process.env.FM_TEST_DB");
 src=src.replace(/const \[bp,pp,cp\]=ports,base=`http:\/\/127\.0\.0\.1:\$\{bp\}`,front=`http:\/\/127\.0\.0\.1:\$\{pp\}`,site=/,"const [bp,pp,cp]=ports,base=process.env.FM_TEST_BASE,front=base,site=");
 src=src.replace("const screenshots=path.join(client,'test-results','screenshots')","const screenshots=path.join(temp,'screenshots')");
 src=src.replace(/ execFileSync\(python,\['-B','-m','product_backend\.manage'[\s\S]*? browser=await chromium\.launch/, ' browser=await chromium.launch');
 if(!src.includes('base=process.env.FM_TEST_BASE')||src.includes("product_backend.manage','init-ingestion"))throw Error('Browser test adaptation failed');
 const file=path.join(dir,'browser.mjs');fs.writeFileSync(file,src);
 const p=spawn(process.execPath,[file],{cwd:root,env:{...process.env,FM_TEST_BASE:front,FM_TEST_DB:db},stdio:'inherit',windowsHide:true});
 const exit=await new Promise(r=>p.on('exit',r));sample();await new Promise(r=>setTimeout(r,1500));
 console.log('BROWSER RESULT',JSON.stringify({exit,peakSampledMiB:peak,samples,oom:docker(['inspect','-f','{{.State.OOMKilled}}',name]),timings}));
 if(exit!==0)process.exitCode=exit||1;
}catch(e){console.error('BROWSER TEST FAIL',e.message);process.exitCode=1}
finally{if(timer)clearInterval(timer);if(proxy)await new Promise(r=>proxy.close(r));if(started)try{docker(['rm','-f',name])}catch{}console.log('EVIDENCE',dir)}
