import http from 'node:http';
import {readFile} from 'node:fs/promises';
const port=Number(process.env.FRICTIONMAP_FIXTURE_PORT||5175);
const files={'/':['index.html','text/html; charset=utf-8'],'/fixture.js':['fixture.js','application/javascript; charset=utf-8'],'/fixture.css':['fixture.css','text/css; charset=utf-8']};
http.createServer(async(req,res)=>{const pathname=new URL(req.url,'http://127.0.0.1').pathname;const entry=files[pathname];if(!entry){res.writeHead(404);res.end('Not found');return}try{const data=await readFile(new URL('./'+entry[0],import.meta.url));res.writeHead(200,{'Content-Type':entry[1],'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'});res.end(data)}catch{res.writeHead(500);res.end('Fixture unavailable')}}).listen(port,'127.0.0.1',()=>console.log(`Fixture running at http://127.0.0.1:${port}`));
