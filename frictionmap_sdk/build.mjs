import {readFile,writeFile,mkdir} from 'node:fs/promises';
import {createRequire} from 'node:module';
const require=createRequire(import.meta.url);
const esbuild=require('../developer_portal/node_modules/esbuild');
const source=await readFile(new URL('./src/index.ts',import.meta.url),'utf8');
const result=await esbuild.transform(source,{loader:'ts',minify:true,format:'iife',globalName:'FrictionMapSDK',target:'es2020',legalComments:'none'});
await mkdir(new URL('./dist/',import.meta.url),{recursive:true});
await writeFile(new URL('./dist/frictionmap-sdk-1.0.0.js',import.meta.url),result.code,'utf8');
console.log(`Built frictionmap-sdk-1.0.0.js (${Buffer.byteLength(result.code)} bytes)`);
