"""One worker behind an explicitly configured hosting ingress."""
import uvicorn
from .config import Settings

def run():
    settings=Settings.from_env()
    if settings.environment!='production' or not (settings.proxy_mode or settings.render_free):
        raise ValueError('Hosted server requires an explicit production hosting mode')
    uvicorn.run('product_backend.hosted:create_hosted_app',factory=True,
                host=settings.host,port=settings.port,workers=1,access_log=False,
                log_level=settings.log_level,proxy_headers=settings.proxy_mode,
                forwarded_allow_ips=','.join(settings.trusted_proxies) if settings.proxy_mode else '')

if __name__=='__main__':
    run()
