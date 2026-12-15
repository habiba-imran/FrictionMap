import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import net from 'node:net';
import http from 'node:http';
import https from 'node:https';
import {spawn,execFileSync} from 'node:child_process';
import {pathToFileURL} from 'node:url';
import crypto from 'node:crypto';

const root=process.cwd(),client=path.join(root,'client_demo');
fs.mkdirSync(path.join(root,'scratch'),{recursive:true});
const dir=fs.mkdtempSync(path.join(root,'scratch','d2-isolated-'));
const data=path.join(dir,'data');fs.mkdirSync(data);
const unique='fm-d2-'+crypto.randomBytes(5).toString('hex');
const ports=async()=>{const s=net.createServer();await new Promise(r=>s.listen(0,'127.0.0.1',r));const port=s.address().port;await new Promise(r=>s.close(r));return port};
const proxyPort=await ports(),base=`https://127.0.0.1:${proxyPort}`,db=path.join(data,'product.sqlite');
const cert=path.join(dir,'cert.pem'),key=path.join(dir,'key.pem');
execFileSync('C:/Program Files/Git/usr/bin/openssl.exe',['req','-x509','-newkey','rsa:2048','-nodes','-keyout',key,'-out',cert,'-days','1','-subj','/CN=localhost','-addext','subjectAltName=IP:127.0.0.1'],{stdio:'ignore'});
let proxy,containerStarted=false,statsTimer,peak=0,samples=0,sampling=false;
const timings={};
const docker=(args)=>execFileSync('docker',args,{encoding:'utf8',stdio:['ignore','pipe','pipe']}).trim();
function sample(){if(sampling)return;sampling=true;const p=spawn('docker',['stats','--no-stream','--format','{{.MemUsage}}',unique],{windowsHide:true});let out='';p.stdout.on('data',x=>out+=x);p.on('close',()=>{const m=out.split('/')[0].trim().match(/^([\d.]+)\s*(GiB|MiB|KiB|B)$/);if(m){const factor={GiB:1024,MiB:1,KiB:1/1024,B:1/1048576}[m[2]];peak=Math.max(peak,Number(m[1])*factor);samples++}sampling=false});p.on('error',()=>{sampling=false})}
try{
 const start=Date.now();
 const runArgs=['run','-d','--name',unique,'--memory=512m','--memory-swap=512m','--cpus=0.1','-p','127.0.0.1::10000',
  '--mount',`type=bind,source=${data},target=/var/data`,
  '-e','FRICTIONMAP_PRODUCT_ENV=production','-e','FRICTIONMAP_PRODUCT_TLS_MODE=proxy',
  '-e','FRICTIONMAP_PRODUCT_TRUSTED_PROXIES=172.17.0.1','-e',`FRICTIONMAP_PRODUCT_FRONTEND_ORIGINS=${base}`,
  '-e','PORT=10000','-e','FRICTIONMAP_PRODUCT_HOST=0.0.0.0',
  '-e','FRICTIONMAP_PRODUCT_DB=/var/data/product.sqlite','-e','FRICTIONMAP_DB_MODE=persistent',
  '-e','FRICTIONMAP_PERSISTENT_MOUNT=/var/data','-e','FRICTIONMAP_HOSTED_INFERENCE=1',
  'frictionmap-d2-local:verify'];
 docker(runArgs);containerStarted=true;
 let port=Number(docker(['port',unique,'10000/tcp']).match(/:(\d+)$/)[1]);
 proxy=https.createServer({key:fs.readFileSync(key),cert:fs.readFileSync(cert)},(req,res)=>{
   const started=performance.now(),headers={...req.headers,'x-forwarded-proto':'https','x-forwarded-for':'127.0.0.1'};
   const upstream=http.request({host:'127.0.0.1',port,path:req.url,method:req.method,headers},r=>{
     res.writeHead(r.statusCode,r.headers);r.pipe(res);r.on('end',()=>{
       let kind=req.url.startsWith('/api/v1/ingest/')?'ingestion':req.url.includes('/analytics/')?'dashboard':req.url.startsWith('/api/')?'api':'assets';
       if(req.url.includes('/finalize'))kind='finalize_and_analytics';(timings[kind]??=[]).push(Math.round(performance.now()-started));
     });
   });upstream.on('error',()=>{if(!res.headersSent)res.writeHead(502);res.end()});req.pipe(upstream);
 });await new Promise(r=>proxy.listen(proxyPort,'127.0.0.1',r));
 statsTimer=setInterval(sample,2500);let status=0;
 for(let i=0;i<180;i++){
   await new Promise(r=>setTimeout(r,1000));
   try{status=await new Promise((resolve,reject)=>{https.get(base+'/readyz',{ca:fs.readFileSync(cert),timeout:3000},r=>{r.resume();resolve(r.statusCode)}).on('error',reject)});if(status===200)break}catch{}
   if(docker(['inspect','-f','{{.State.Running}}',unique])!=='true')throw Error('Container exited: '+docker(['logs',unique]));
 }
 if(status!==200)throw Error('Readiness failed HTTP '+status+'; '+docker(['logs',unique]));
 const startupMs=Date.now()-start;sample();await new Promise(r=>setTimeout(r,1500));const idle=peak;
 console.log('READY',JSON.stringify({startupMs,idlePeakMiB:idle,dbExists:fs.existsSync(db)}));
 let api=fs.readFileSync(path.join(root,'product_backend','smoke_analytics.py'),'utf8');
 api=api.replace('from .database import','from product_backend.database import').replace('from .ingestion import','from product_backend.ingestion import');
 api=api.replace("path=Path(temp)/'product.sqlite';db=Database(path);db.initialize();db.migrate_ingestion_v2()","path=Path(os.environ['FM_TEST_DB']);db=Database(path)");
 api=api.replace(/        def stop\(\):[\s\S]*?        try:\n            base=start\(\)/,"        def stop(): pass\n        def start(): return os.environ['FM_TEST_BASE']\n        try:\n            base=start()");
 api=api.replaceAll('timeout=30,trust_env=False)',"timeout=30,trust_env=False,verify=os.environ['FM_TEST_CERT'])");
 api=api.replace('PASS restart persistence, two-developer isolation','PASS two-developer isolation');
 api=api.replace('PASS owned server stopped and isolated temporary data removed','PASS isolated HTTPS fixture checks finished');
 if(!api.includes("def start(): return os.environ['FM_TEST_BASE']"))throw Error('API test adaptation failed');
 const apiScript=path.join(dir,'api_smoke.py');fs.writeFileSync(apiScript,api);
 const ap=spawn(path.join(root,'.venv','Scripts','python.exe'),['-B',apiScript],{cwd:root,env:{...process.env,FM_TEST_BASE:base,FM_TEST_DB:db,FM_TEST_CERT:cert,PYTHONPATH:root},stdio:'inherit',windowsHide:true});
 const apiExit=await new Promise(r=>ap.on('exit',r));if(apiExit!==0)throw Error('HTTPS analytics smoke failed: '+apiExit);
 console.log('HTTPS API smoke passed with explicit certificate verification');
 {
   const before=execFileSync(path.join(root,'.venv','Scripts','python.exe'),['-c',"import sqlite3,sys,json;c=sqlite3.connect('file:'+sys.argv[1]+'?mode=ro',uri=True);print(json.dumps([c.execute('select count(*) from '+t).fetchone()[0] for t in ('developers','projects','task_attempts')]))",db],{encoding:'utf8'}).trim();
   docker(['rm','-f',unique]);containerStarted=false;docker(runArgs);containerStarted=true;
   port=Number(docker(['port',unique,'10000/tcp']).match(/:(\d+)$/)[1]);let ready=false;
   for(let i=0;i<120;i++){await new Promise(r=>setTimeout(r,1000));try{const s=await new Promise((resolve,reject)=>https.get(base+'/readyz',{ca:fs.readFileSync(cert),timeout:3000},r=>{r.resume();resolve(r.statusCode)}).on('error',reject));if(s===200){ready=true;break}}catch{}}
   const after=execFileSync(path.join(root,'.venv','Scripts','python.exe'),['-c',"import sqlite3,sys,json;c=sqlite3.connect('file:'+sys.argv[1]+'?mode=ro',uri=True);print(json.dumps([c.execute('select count(*) from '+t).fetchone()[0] for t in ('developers','projects','task_attempts')]))",db],{encoding:'utf8'}).trim();
   if(!ready||before!==after)throw Error('Mounted database restart preservation failed');
   sample();await new Promise(r=>setTimeout(r,1500));
   console.log('CONTAINER',JSON.stringify({browser:'not run',peakSampledMiB:peak,samples,oom:docker(['inspect','-f','{{.State.OOMKilled}}',unique]),timings,persistence:{before,after}}));
 }
}catch(e){console.error('FAIL',e.message);process.exitCode=1}
finally{if(statsTimer)clearInterval(statsTimer);if(proxy)await new Promise(r=>proxy.close(r));if(containerStarted){try{docker(['rm','-f',unique])}catch(e){console.error('Container cleanup failed',unique)}}console.log('EVIDENCE',dir)}
