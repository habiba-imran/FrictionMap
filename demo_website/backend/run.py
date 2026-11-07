"""Bind only loopback; never expose local participant exports on the LAN."""
import uvicorn
import os
from pathlib import Path

if __name__=='__main__':
    if os.environ.get('FRICTIONMAP_BACKEND_PID'):
        Path(os.environ['FRICTIONMAP_BACKEND_PID']).write_text(str(os.getpid()))
    uvicorn.run('backend.main:app',host='127.0.0.1',port=8000,access_log=False)
