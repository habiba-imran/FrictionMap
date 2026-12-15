// Isolated HTTPS proxy fixture; the Render-specific ingress assumption itself
// must still be checked on Render. Never use this proxy outside local testing.
import fs from 'node:fs';
import path from 'node:path';
import net from 'node:net';
import http from 'node:http';
import https from 'node:https';
import crypto from 'node:crypto';
import {execFileSync,spawn} from 'node:child_process';

const root=process.cwd(), canonical='https://frictionmap-fixture.onrender.com';
fs.mkdirSync(path.join(root,'scratch'),{recursive:true});
const dir=fs.mkdtempSync(path.join(root,'scratch','d2-render-free-'));
const data=path.join(dir,'data');fs.mkdirSync(data);
const cert=path.join(dir,'cert.pem'),key=path.join(dir,'key.pem');
execFileSync('C:/Program Files/Git/usr/bin/openssl.exe',['req','-x509','-newkey','rsa:2048','-nodes','-keyout',key,'-out',cert,'-days','1','-subj','/CN=localhost','-addext','subjectAltName=IP:127.0.0.1'],{stdio:'ignore'});
const name='fm-d2-render-free-'+crypto.randomBytes(6).toString('hex');
const docker=args=>execFileSync('docker',args,{encoding:'utf8',stdio:['ignore','pipe','pipe']}).trim();
const listener=net.createServer();await new Promise(r=>listener.listen(0,'127.0.0.1',r));
const proxyPort=listener.address().port;await new Promise(r=>listener.close(r));
const base=`https://127.0.0.1:${proxyPort}`;
let proxy,started=false,timer,peak=0,samples=0,sampling=false;
function sample(){
 if(sampling)return;sampling=true;
 const p=spawn('docker',['stats','--no-stream','--format','{{.MemUsage}}',name],{windowsHide:true});let out='';
 p.stdout.on('data',x=>out+=x);p.on('close',()=>{const m=out.split('/')[0].trim().match(/^([\d.]+)\s*(GiB|MiB|KiB|B)$/);
  if(m){peak=Math.max(peak,Number(m[1])*({GiB:1024,MiB:1,KiB:1/1024,B:1/1048576}[m[2]]));samples++}sampling=false});
 p.on('error',()=>sampling=false);
}
function request(url,headers={}){return new Promise((resolve,reject)=>https.get(base+url,{ca:fs.readFileSync(cert),headers,timeout:10000},r=>{let body='';r.on('data',x=>body+=x);r.on('end',()=>resolve({status:r.statusCode,body}))}).on('error',reject))}
try{
 const start=Date.now();
 docker(['run','-d','--name',name,'--memory=512m','--memory-swap=512m','--cpus=0.1','-p','127.0.0.1::10000',
  '--mount',`type=bind,source=${data},target=/var/data`,
  '-e','PORT=10000','-e','FRICTIONMAP_PRODUCT_ENV=production','-e','FRICTIONMAP_PRODUCT_TLS_MODE=render-free',
  '-e',`FRICTIONMAP_PRODUCT_FRONTEND_ORIGINS=${canonical}`,'-e',`FRICTIONMAP_PRODUCT_CANONICAL_ORIGIN=${canonical}`,
  '-e','FRICTIONMAP_PRODUCT_DB=/var/data/product.sqlite','-e','FRICTIONMAP_DB_MODE=temporary','-e','FRICTIONMAP_HOSTED_INFERENCE=1',
  '-e','RENDER=true','-e','RENDER_SERVICE_TYPE=web','-e',`RENDER_EXTERNAL_URL=${canonical}`,'frictionmap-d2-render-free:verify']);
 started=true;const port=Number(docker(['port',name,'10000/tcp']).match(/:(\d+)$/)[1]);
 proxy=https.createServer({key:fs.readFileSync(key),cert:fs.readFileSync(cert)},(req,res)=>{
  const headers={...req.headers,host:'frictionmap-fixture.onrender.com','x-forwarded-proto':'http','x-forwarded-for':'203.0.113.77'};
  const upstream=http.request({host:'127.0.0.1',port,path:req.url,method:req.method,headers},r=>{res.writeHead(r.statusCode,r.headers);r.pipe(res)});
  upstream.on('error',()=>{if(!res.headersSent)res.writeHead(502);res.end()});req.pipe(upstream);
 });await new Promise(r=>proxy.listen(proxyPort,'127.0.0.1',r));
 timer=setInterval(sample,2500);let ready=false;
 for(let i=0;i<240;i++){
  await new Promise(r=>setTimeout(r,1000));try{if((await request('/readyz')).status===200){ready=true;break}}catch{}
  if(docker(['inspect','-f','{{.State.Running}}',name])!=='true')throw Error('Container stopped: '+docker(['logs',name]));
 }
 if(!ready)throw Error('Readiness timed out');
 console.log('READY',JSON.stringify({startupMs:Date.now()-start}));
 for(const [url,expected,headers] of [['/',200,{}],['/api',404,{accept:'text/html'}],['/sdk/frictionmap-sdk-1.0.0.js',200,{}]]){
  const response=await request(url,headers);if(response.status!==expected)throw Error(`${url}: expected ${expected}, got ${response.status}`);
  console.log('PASS route',url,response.status);
 }
 let api=fs.readFileSync(path.join(root,'product_backend','smoke_analytics.py'),'utf8');
 api=api.replace('from .database import','from product_backend.database import').replace('from .ingestion import','from product_backend.ingestion import');
 api=api.replace("path=Path(temp)/'product.sqlite';db=Database(path);db.initialize();db.migrate_ingestion_v2()","path=Path(os.environ['FM_TEST_DB']);db=Database(path)");
 api=api.replace(/        def stop\(\):[\s\S]*?        try:\n            base=start\(\)/,"        def stop(): pass\n        def start(): return os.environ['FM_TEST_BASE']\n        try:\n            base=start()");
 api=api.replaceAll('timeout=30,trust_env=False)',"timeout=30,trust_env=False,verify=os.environ['FM_TEST_CERT'])");
 api=api.replace("                _,h_d,d=create('normal');record(d,h_d,[100])","                return  # Other historical checks are outside this focused run.");
 if(!api.includes("def start(): return os.environ['FM_TEST_BASE']")||!api.includes('return  # Other historical checks'))throw Error('Fixture adaptation failed');
 const file=path.join(dir,'api_smoke.py');fs.writeFileSync(file,api);
 const child=spawn(path.join(root,'.venv','Scripts','python.exe'),['-B',file],{cwd:root,stdio:'inherit',windowsHide:true,
  env:{...process.env,PYTHONPATH:root,FM_TEST_BASE:base,FM_TEST_DB:path.join(data,'product.sqlite'),FM_TEST_CERT:cert}});
 const exit=await new Promise(r=>child.on('exit',r));if(exit!==0)throw Error('Focused inference fixture failed: '+exit);
 sample();await new Promise(r=>setTimeout(r,1500));
 console.log('PASS render-free container',JSON.stringify({sampledPeakMiB:peak,samples,oom:docker(['inspect','-f','{{.State.OOMKilled}}',name])}));
}catch(e){console.error('FAIL',e.message);process.exitCode=1}
finally{if(timer)clearInterval(timer);if(proxy)await new Promise(r=>proxy.close(r));if(started)try{docker(['rm','-f',name])}catch(e){console.error('Cleanup failed',name)}console.log('EVIDENCE',dir)}
