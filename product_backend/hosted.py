"""Fail-closed hosted application. The local development entry point is unchanged."""
import os
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .config import ROOT, Settings, origin
from .deployment_store import prepare_store
from .main import create_app
from .storage import schema_version
from .product_prediction import (_training_ranges, _verified_pipeline, sha, MODEL, LOCK, MANIFEST,
                                 TRUSTED_MODEL_SHA256, TRUSTED_LOCK_SHA256, TRUSTED_MANIFEST_SHA256)
from .sdk_delivery import SDK_ARTIFACT

PORTAL=ROOT/'developer_portal'/'dist'


def create_hosted_app():
    settings=Settings.from_env()
    if settings.environment!='production' or not (settings.proxy_mode or settings.render_free):
        raise ValueError('Hosted startup requires production and an explicit hosting mode')
    if os.environ.get('FRICTIONMAP_HOSTED_INFERENCE')!='1':
        raise ValueError('Hosted inference must be explicitly configured')
    mode=os.environ.get('FRICTIONMAP_DB_MODE','')
    mount=os.environ.get('FRICTIONMAP_PERSISTENT_MOUNT') or None
    if settings.render_free:
        try: render_origin=origin(os.environ.get('RENDER_EXTERNAL_URL',''))
        except ValueError: render_origin=None
        if (os.environ.get('RENDER')!='true' or os.environ.get('RENDER_SERVICE_TYPE')!='web' or
            render_origin!=settings.canonical_origin or (settings.database_engine=='sqlite' and mode!='temporary') or mount is not None):
            raise ValueError('Render Free mode requires the matching Render web service and temporary storage')
    if settings.database_engine=='sqlite':
        prepare_store(settings.database,mode=mode,persistent_mount=mount)
    elif mode or mount:
        raise ValueError('PostgreSQL cannot specify SQLite deployment settings')
    index=PORTAL/'index.html'
    assets=PORTAL/'assets'
    if not index.is_file() or not assets.is_dir() or not SDK_ARTIFACT.is_file():
        raise ValueError('Required hosted assets are missing')
    _verified_pipeline()
    _training_ranges()
    app=create_app(settings)
    hosts=[urlsplit(value).hostname for value in settings.frontend_origins]
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=hosts)
    app.mount('/assets',StaticFiles(directory=assets,follow_symlink=False),name='portal-assets')

    @app.get('/readyz',include_in_schema=False)
    def readiness():
        try:
            with app.state.db.connect() as db:
                ok=schema_version(db)==2 and db.execute('SELECT 1').fetchone()[0]==1
            if not ok or not index.is_file() or not assets.is_dir() or not SDK_ARTIFACT.is_file():
                raise ValueError('Unavailable')
            if (sha(MODEL)!=TRUSTED_MODEL_SHA256 or sha(LOCK)!=TRUSTED_LOCK_SHA256 or
                sha(MANIFEST)!=TRUSTED_MANIFEST_SHA256):
                raise ValueError('Unavailable')
            _verified_pipeline()
            return {'status':'ready'}
        except Exception:
            return JSONResponse({'status':'unavailable'},status_code=503)

    @app.get('/',include_in_schema=False)
    def portal_index(): return FileResponse(index,media_type='text/html')

    @app.get('/{path:path}',include_in_schema=False)
    def portal_route(path:str,request:Request):
        # Only browser document navigation receives the SPA entry point.
        # Unknown APIs and arbitrary files always return JSON 404.
        if (path.partition('/')[0] in ('api','sdk','assets') or '.' in path or
            'text/html' not in request.headers.get('accept','')):
            return JSONResponse({'detail':'Not found'},status_code=404)
        return FileResponse(index,media_type='text/html')
    return app
