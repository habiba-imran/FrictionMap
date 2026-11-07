// Small local launcher with an owned PID record for test teardown on Windows.
import {spawn} from 'node:child_process';
import fs from 'node:fs';
const child=spawn(process.execPath,['node_modules/vite/bin/vite.js','preview','frontend','--configLoader','native','--host','127.0.0.1','--port','5173','--strictPort'],{stdio:'inherit'});
if(process.env.FRICTIONMAP_FRONTEND_PID)fs.writeFileSync(process.env.FRICTIONMAP_FRONTEND_PID,String(child.pid));
child.on('exit',code=>process.exit(code??0));
for(const signal of ['SIGINT','SIGTERM'])process.on(signal,()=>{child.kill();process.exit(0);});
