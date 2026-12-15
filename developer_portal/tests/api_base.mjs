import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import vm from 'node:vm';
import {transform} from 'esbuild';

const source = await readFile(new URL('../src/api.ts', import.meta.url), 'utf8');
async function apiBase(configured, origin) {
  const {code} = await transform(source, {loader:'ts', format:'cjs',
    define:{'import.meta.env.VITE_API_BASE_URL': JSON.stringify(configured)}});
  const module = {exports:{}};
  vm.runInNewContext(code, {module, exports:module.exports, window:{location:{origin}}});
  return module.exports.API_BASE;
}
assert.equal(await apiBase('', 'https://portal.example.invalid'), 'http://127.0.0.1:8010');
assert.equal(await apiBase('same-origin', 'https://portal.example.invalid'), 'https://portal.example.invalid');
assert.equal(await apiBase('https://api.example.invalid/', 'https://portal.example.invalid'), 'https://api.example.invalid');
console.log('PASS: local default, explicit same-origin and explicit API origin');
