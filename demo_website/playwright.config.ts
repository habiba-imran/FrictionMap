import {defineConfig,chromium} from 'playwright/test';
import path from 'node:path';
import fs from 'node:fs';
const python=path.resolve(process.env.FRICTIONMAP_PYTHON||(process.platform==='win32'?'.venv/Scripts/python.exe':'.venv/bin/python'));
const appRoot=process.cwd();
const outputRoot=process.env.FRICTIONMAP_TEST_OUTPUT||path.join(appRoot,'test-results');
const db=process.env.FRICTIONMAP_TEST_DB||path.join(appRoot,'test-results',`study-${Date.now()}.sqlite`);
// Each run gets an isolated database. Workers inherit the same run path; no data is deleted.
process.env.FRICTIONMAP_TEST_DB=db;
process.env.FRICTIONMAP_TEST_RUN=path.basename(db);
process.env.FRICTIONMAP_BACKEND_PID=path.join(outputRoot,path.basename(db)+'.backend.pid');
process.env.FRICTIONMAP_FRONTEND_PID=path.join(outputRoot,path.basename(db)+'.frontend.pid');
fs.mkdirSync(path.dirname(db),{recursive:true});
fs.mkdirSync(outputRoot,{recursive:true});
fs.writeFileSync(path.join(outputRoot,'last-run-db.txt'),db);
let executable=process.env.FRICTIONMAP_BROWSER;
if(!executable&&!fs.existsSync(chromium.executablePath())&&process.platform==='win32'){
  const cache=path.join(process.env.LOCALAPPDATA||'','ms-playwright');
  if(fs.existsSync(cache)){
    executable=fs.readdirSync(cache).filter(n=>/^chromium-\d+$/.test(n)).sort((a,b)=>Number(b.split('-')[1])-Number(a.split('-')[1])).map(n=>path.join(cache,n,'chrome-win64','chrome.exe')).find(p=>fs.existsSync(p));
  }
}
export default defineConfig({
  globalTeardown:'./tests/teardown.ts',
  testDir:'./tests',testMatch:'*.spec.ts',fullyParallel:false,workers:1,retries:0,timeout:60000,
  outputDir:path.join(outputRoot,'browser'),reporter:[['list'],['json',{outputFile:path.join(outputRoot,'playwright-results.json')}]],
  use:{baseURL:'http://127.0.0.1:5173',browserName:'chromium',headless:true,launchOptions:executable?{executablePath:executable}:{},screenshot:'only-on-failure',trace:'off',viewport:{width:1366,height:950}},
  webServer:[
    {command:`"${python}" -m backend.run`,url:'http://127.0.0.1:8000/api/health',reuseExistingServer:false,timeout:60000,
     env:{FRICTIONMAP_DB:db,FRICTIONMAP_PHASE:'qa',FRICTIONMAP_EXPORT_DIR:path.join(appRoot,'test-results','e2e-exports'),FRICTIONMAP_TEST_RUN:process.env.FRICTIONMAP_TEST_RUN!,FRICTIONMAP_BACKEND_PID:process.env.FRICTIONMAP_BACKEND_PID!,FRICTIONMAP_TIMEOUT_MS:'20000',PYTHONDONTWRITEBYTECODE:'1'}},
    {command:'npm run dev',url:'http://127.0.0.1:5173',reuseExistingServer:false,timeout:60000},
  ],
});
