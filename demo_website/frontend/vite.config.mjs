import {defineConfig} from 'vite';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
const directory=path.dirname(fileURLToPath(import.meta.url));
export default defineConfig({
  esbuild:{jsx:'automatic'},
  server:{host:'127.0.0.1',port:5173,strictPort:true,fs:{allow:[path.resolve(directory,'..')]},proxy:{'/api':'http://127.0.0.1:8000'}},
  build:{outDir:'dist'},
  preview:{host:'127.0.0.1',port:5173,strictPort:true,proxy:{'/api':'http://127.0.0.1:8000'}},
});
