// Offline fallback: copy the dependency closure from read-only installed package stores.
// Normal setup is npm install. No source store is changed, and no global links are created.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
const root=path.dirname(fileURLToPath(import.meta.url));
const stores=process.argv.slice(2);
const chosen={};
function locate(name,from){
  const candidates=[];
  for(let base=from;base&&path.dirname(base)!==base;base=path.dirname(base)) candidates.push(path.join(base,'node_modules',name));
  candidates.push(...stores.map(p=>path.join(p,name)));
  return candidates.find(p=>fs.existsSync(path.join(p,'package.json')));
}
function copy(name,from,optional=false){
  const src=locate(name,from);
  if(!src){if(optional)return;throw new Error(`Offline dependency unavailable: ${name}`);}
  const pkg=JSON.parse(fs.readFileSync(path.join(src,'package.json'),'utf8'));
  if(chosen[name])return;
  chosen[name]=pkg.version;
  const dst=path.join(root,'node_modules',name);
  fs.mkdirSync(path.dirname(dst),{recursive:true});
  fs.cpSync(src,dst,{recursive:true,dereference:true});
  for(const dependency of Object.keys(pkg.dependencies||{}))copy(dependency,src);
  for(const dependency of Object.keys(pkg.optionalDependencies||{}))copy(dependency,src,true);
}
for(const name of ['react','react-dom','vite','typescript','@types/react','@types/react-dom','@types/node','playwright'])copy(name,root);
fs.writeFileSync(path.join(root,'offline_node_versions.json'),JSON.stringify(chosen,null,2));
console.log(JSON.stringify(chosen,null,2));
