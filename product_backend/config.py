"""Explicit configuration for the local product API."""
from __future__ import annotations
from dataclasses import dataclass
import ipaddress
import os
from pathlib import Path
import re
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parents[1]


def origin(value: str) -> str:
    """Normalize an exact HTTP(S) origin; never make a network request."""
    if not isinstance(value,str) or len(value)>2048 or any(c in value for c in '\r\n\t\\?#') or '*' in value:
        raise ValueError('Invalid origin')
    try:
        u=urlsplit(value)
        if u.scheme.lower() not in ('http','https') or not u.hostname or u.username is not None or u.password is not None:
            raise ValueError('Invalid origin')
        if u.path not in ('','/') or u.query or u.fragment or u.netloc.endswith(':'):
            raise ValueError('Origin must not include a path, query or fragment')
        host=u.hostname.encode('idna').decode('ascii').lower()
        port=u.port
        if port is not None and not 1<=port<=65535: raise ValueError('Invalid port')
        try:
            ip=ipaddress.ip_address(host)
            host=f'[{ip.compressed}]' if ip.version==6 else ip.compressed
        except ValueError:
            if len(host)>253 or not all(re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?',part) for part in host.split('.')):
                raise ValueError('Invalid host')
        scheme=u.scheme.lower()
        suffix='' if port is None or (scheme,port) in (('http',80),('https',443)) else f':{port}'
        return f'{scheme}://{host}{suffix}'
    except (ValueError,UnicodeError):
        raise ValueError('Invalid origin') from None


def website_url(value: str) -> tuple[str,str]:
    if not isinstance(value,str) or len(value)>2048 or any(c in value for c in '\r\n\t\\?#'):
        raise ValueError('Invalid website URL')
    try:
        u=urlsplit(value)
        if u.query or u.fragment: raise ValueError('Query and fragment are not allowed')
        base=origin(f'{u.scheme}://{u.netloc}')
        if any(ord(c)<32 for c in u.path): raise ValueError('Invalid path')
        return base+(u.path or ''),base
    except ValueError:
        raise ValueError('Invalid website URL') from None


@dataclass(frozen=True)
class Settings:
    environment: str='development'
    database: Path=ROOT/'product_backend'/'data'/'product.sqlite'
    host: str='127.0.0.1'
    port: int=8010
    frontend_origins: tuple[str,...]=('http://127.0.0.1:5174',)
    session_seconds: int=28800
    max_body_bytes: int=65536
    auth_attempts: int=10
    auth_window_seconds: int=60
    max_projects: int=50
    log_level: str='warning'
    tls_cert: str|None=None
    tls_key: str|None=None
    proxy_mode: bool=False
    trusted_proxies: tuple[str,...]=()
    render_free: bool=False
    canonical_origin: str|None=None

    def __post_init__(self):
        if self.environment not in ('development','test','production'): raise ValueError('Invalid environment')
        object.__setattr__(self,'database',Path(self.database).resolve())
        protected=('demo_website','datasets','handoff','artifacts','results','docs','.git')
        if any(self.database.is_relative_to(ROOT/p) for p in protected): raise ValueError('Product database path is protected')
        if self.database==ROOT/'product_backend'/'data' or self.database.suffix.lower() not in ('.sqlite','.db'):
            raise ValueError('Choose a product SQLite database file')
        origins=tuple(origin(x) for x in self.frontend_origins)
        if not origins or len(set(origins))!=len(origins) or len(origins)>10: raise ValueError('Invalid frontend origins')
        object.__setattr__(self,'frontend_origins',origins)
        if self.environment in ('development','test') and self.host not in ('127.0.0.1','::1','localhost'):
            raise ValueError('Development host must be loopback')
        if self.render_free:
            if (self.environment!='production' or self.proxy_mode or self.trusted_proxies or
                self.tls_cert or self.tls_key or not self.canonical_origin):
                raise ValueError('Render Free mode requires its canonical HTTPS origin and no proxy or direct TLS settings')
            canonical=origin(self.canonical_origin)
            host=urlsplit(canonical).hostname
            if (not canonical.startswith('https://') or len(origins)!=1 or origins[0]!=canonical or
                not host.endswith('.onrender.com') or host=='onrender.com' or urlsplit(canonical).port is not None):
                raise ValueError('Render Free mode requires one exact onrender.com HTTPS origin')
            object.__setattr__(self,'canonical_origin',canonical)
        elif self.canonical_origin:
            raise ValueError('Canonical origin is reserved for Render Free mode')
        if self.proxy_mode:
            if self.environment!='production' or self.tls_cert or self.tls_key or not self.trusted_proxies:
                raise ValueError('Proxy mode requires explicit trusted proxies and no local TLS')
            for proxy in self.trusted_proxies:
                try: network=ipaddress.ip_network(proxy,strict=False)
                except ValueError: raise ValueError('Invalid trusted proxy address or network') from None
                if network.prefixlen==0: raise ValueError('Wildcard proxy trust is forbidden')
        if self.environment=='production' and ((not self.proxy_mode and not self.render_free and (not self.tls_cert or not self.tls_key)) or any(not x.startswith('https://') for x in origins)):
            raise ValueError('Production requires TLS certificate, key and HTTPS frontend origins')
        if not 1<=self.port<=65535 or not 60<=self.session_seconds<=604800: raise ValueError('Invalid port or session lifetime')
        if not 1024<=self.max_body_bytes<=1048576 or not 1<=self.auth_attempts<=1000 or not 1<=self.auth_window_seconds<=3600 or not 1<=self.max_projects<=1000:
            raise ValueError('Invalid resource limits')
        if self.log_level not in ('warning','error','critical'): raise ValueError('Only safe logging levels are supported')

    @classmethod
    def from_env(cls):
        def get(name,default): return os.environ.get('FRICTIONMAP_PRODUCT_'+name,default)
        tls_mode=get('TLS_MODE','direct')
        proxy_mode=tls_mode=='proxy'
        render_free=tls_mode=='render-free'
        if tls_mode not in ('direct','proxy','render-free'): raise ValueError('Invalid TLS mode')
        if get('ENV','development')=='production':
            required=(('DB','FRONTEND_ORIGINS','TRUSTED_PROXIES') if proxy_mode else
                      ('DB','FRONTEND_ORIGINS','CANONICAL_ORIGIN') if render_free else
                      ('DB','FRONTEND_ORIGINS','TLS_CERT','TLS_KEY'))
            for name in required:
                if not os.environ.get('FRICTIONMAP_PRODUCT_'+name):
                    raise ValueError('Production requires explicit database, origins and TLS configuration')
        return cls(environment=get('ENV','development'), database=Path(get('DB',str(ROOT/'product_backend/data/product.sqlite'))),
            host=get('HOST','127.0.0.1'),port=int(get('PORT',os.environ.get('PORT','8010'))),
            frontend_origins=tuple(get('FRONTEND_ORIGINS','http://127.0.0.1:5174').split(',')),
            session_seconds=int(get('SESSION_SECONDS','28800')),max_body_bytes=int(get('MAX_BODY_BYTES','65536')),
            auth_attempts=int(get('AUTH_ATTEMPTS','10')),auth_window_seconds=int(get('AUTH_WINDOW_SECONDS','60')),
            max_projects=int(get('MAX_PROJECTS','50')),log_level=get('LOG_LEVEL','warning'),
            tls_cert=get('TLS_CERT','') or None,tls_key=get('TLS_KEY','') or None,
            proxy_mode=proxy_mode,trusted_proxies=tuple(filter(None,get('TRUSTED_PROXIES','').split(','))),
            render_free=render_free,canonical_origin=get('CANONICAL_ORIGIN','') or None)
