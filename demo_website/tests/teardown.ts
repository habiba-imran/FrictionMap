import fs from 'node:fs';
import path from 'node:path';
export default async function teardown(){
  // Confirm this is the suite's server before stopping any recorded PID.
  const health=await fetch('http://127.0.0.1:8000/api/health').then(r=>r.json()).catch(()=>null);
  if(health?.test_run_id!==process.env.FRICTIONMAP_TEST_RUN)return;
  const expected=path.resolve(process.env.FRICTIONMAP_TEST_OUTPUT||'test-results')+path.sep;
  for(const key of ['FRICTIONMAP_FRONTEND_PID','FRICTIONMAP_BACKEND_PID']){
    const file=process.env[key];
    if(!file||!path.resolve(file).startsWith(expected)||!fs.existsSync(file))continue;
    const pid=Number(fs.readFileSync(file,'utf8'));
    if(Number.isInteger(pid)&&pid>0){try{process.kill(pid);}catch{ /* Already exited. */ }}
  }
}
