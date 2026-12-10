"""Start the separately configured product server; disables access logs."""
import uvicorn
from .config import Settings


if __name__=='__main__':
    settings=Settings.from_env()
    uvicorn.run('product_backend.main:create_app',factory=True,host=settings.host,port=settings.port,
                log_level=settings.log_level,access_log=False,proxy_headers=False,
                ssl_certfile=settings.tls_cert,ssl_keyfile=settings.tls_key)
