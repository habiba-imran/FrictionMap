"""Product app factory. No import-time database creation and no study integration."""
from fastapi import FastAPI,Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse,Response,FileResponse
from .sdk_delivery import SDK_ARTIFACT
from starlette.exceptions import HTTPException as StarletteHTTPException
from .auth import router as auth_router
from .config import Settings
from .storage import create_store,schema_version,DatabaseUnavailable
from contextlib import asynccontextmanager
from starlette.concurrency import run_in_threadpool
from .projects import router as project_router
from .schemas import HealthView
from .security import RateLimiter,hash_password
from .ingestion import router as ingestion_router
from .analytics import router as analytics_router
from .analytics_dashboard import router as dashboard_router
from .config import origin


class BodyLimit:
    """Bound request bodies, including chunked bodies, before parsing."""
    def __init__(self,app,limit): self.app=app;self.limit=limit
    async def __call__(self,scope,receive,send):
        if scope['type']!='http': return await self.app(scope,receive,send)
        chunks=[];size=0
        while True:
            message=await receive()
            if message['type']=='http.disconnect': return
            if message['type']!='http.request': continue
            body=message.get('body',b'');size+=len(body)
            if size>self.limit:
                return await JSONResponse({'detail':'Request too large'},status_code=413)(scope,receive,send)
            chunks.append(body)
            if not message.get('more_body',False): break
        delivered=False
        async def replay():
            nonlocal delivered
            if not delivered:
                delivered=True;return {'type':'http.request','body':b''.join(chunks),'more_body':False}
            return await receive()
        return await self.app(scope,replay,send)


def create_app(settings:Settings|None=None):
    settings=settings or Settings.from_env()
    @asynccontextmanager
    async def lifespan(app):
        try: yield
        finally:
            if hasattr(app.state.db,'close'): await run_in_threadpool(app.state.db.close)
    app=FastAPI(lifespan=lifespan,title='FrictionMap product foundation',version='0.1.0',debug=False)
    app.state.settings=settings;app.state.db=create_store(settings);app.state.db.initialize()
    app.state.limiter=RateLimiter(settings.auth_attempts,settings.auth_window_seconds)
    app.state.public_limiter=RateLimiter(120,60)
    app.state.dummy_hash=hash_password('dummy account timing value')
    app.add_middleware(BodyLimit,limit=settings.max_body_bytes)
    app.add_middleware(CORSMiddleware,allow_origins=list(settings.frontend_origins),allow_credentials=True,
                       allow_methods=['GET','POST','PATCH','PUT'],allow_headers=['Content-Type','X-CSRF-Token'])

    @app.middleware('http')
    async def security_headers(request:Request,call_next):
        if settings.environment=='production' and not settings.render_free and request.url.scheme!='https' and request.url.path!='/readyz':
            return JSONResponse({'detail':'HTTPS required'},status_code=403)
        request_origin=request.headers.get('origin')
        public=request.url.path.startswith(('/api/v1/sdk/','/api/v1/ingest/'))
        if not public and request.method in ('POST','PUT','PATCH','DELETE') and request_origin and request_origin not in settings.frontend_origins:
            return JSONResponse({'detail':'Origin not allowed'},status_code=403)
        if request.url.path in ('/api/v1/auth/register','/api/v1/auth/login') and request.method=='POST':
            try: app.state.limiter.check('render-free-global' if settings.render_free else (request.client.host if request.client else 'unknown'))
            except StarletteHTTPException: return JSONResponse({'detail':'Too many requests'},status_code=429)
        response=await call_next(request)
        response.headers['Cache-Control']='no-store'
        response.headers['X-Content-Type-Options']='nosniff'
        response.headers['Referrer-Policy']='no-referrer'
        response.headers['X-Frame-Options']='DENY'
        if settings.environment=='production': response.headers['Strict-Transport-Security']='max-age=31536000'
        return response

    @app.exception_handler(DatabaseUnavailable)
    async def unavailable_database(request,exc):
        return JSONResponse({'detail':'Product database unavailable'},status_code=503)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request,exc):
        return JSONResponse({'detail':'Invalid request'},status_code=422)

    @app.middleware('http')
    async def public_cors(request:Request,call_next):
        path=request.url.path
        if path=='/sdk/frictionmap-sdk-1.0.0.js':
            response=await call_next(request)
            response.headers['Access-Control-Allow-Origin']='*'
            if 'access-control-allow-credentials' in response.headers: del response.headers['access-control-allow-credentials']
            return response
        if not path.startswith(('/api/v1/sdk/','/api/v1/ingest/')):
            return await call_next(request)
        if settings.environment=='production' and not settings.render_free and request.url.scheme!='https':
            return JSONResponse({'detail':'HTTPS required'},status_code=403)
        try: app.state.public_limiter.check('render-free-global' if settings.render_free else (request.client.host if request.client else 'unknown'))
        except StarletteHTTPException: return JSONResponse({'detail':'Too many requests'},status_code=429)
        raw=request.headers.get('origin')
        try: normalized=origin(raw) if raw else None
        except ValueError: normalized=None
        def approved_origin():
            allowed=False
            if normalized:
                with app.state.db.connect() as db:
                    if request.method=='OPTIONS' and path.startswith('/api/v1/sdk/') and path.endswith('/config'):
                        public_id=path[len('/api/v1/sdk/'):-len('/config')]
                        allowed=bool(db.execute('''SELECT 1 FROM origins o JOIN projects p ON p.id=o.project_id
                            WHERE p.public_id=? AND o.origin=? AND o.active=1 AND p.status='active' LIMIT 1''',
                            (public_id,normalized)).fetchone())
                    else:
                        allowed=bool(db.execute('''SELECT 1 FROM origins o JOIN projects p ON p.id=o.project_id
                            WHERE o.origin=? AND o.active=1 AND p.status='active' LIMIT 1''',(normalized,)).fetchone())
                    if not allowed and path.startswith('/api/v1/ingest/sessions/') and path.endswith('/withdraw'):
                        sid=path[len('/api/v1/ingest/sessions/'):-len('/withdraw')]
                        if schema_version(db)==2:
                            allowed=bool(db.execute('SELECT 1 FROM visitor_sessions WHERE id=? AND origin=?',(sid,normalized)).fetchone())
            return allowed
        try:
            allowed=await run_in_threadpool(approved_origin)
        except DatabaseUnavailable:
            return JSONResponse({'detail':'Product database unavailable'},status_code=503)
        if request.method=='OPTIONS':
            method=request.headers.get('access-control-request-method','').upper()
            headers={h.strip().lower() for h in request.headers.get('access-control-request-headers','').split(',') if h.strip()}
            if not allowed or method not in ('GET','POST') or not headers<={'authorization','content-type'}:
                return JSONResponse({'detail':'Origin or preflight not allowed'},status_code=403)
            return Response(status_code=204,headers={'Access-Control-Allow-Origin':raw,'Vary':'Origin',
                'Access-Control-Allow-Methods':'GET, POST','Access-Control-Allow-Headers':'Authorization, Content-Type'})
        if not allowed: return JSONResponse({'detail':'Origin not allowed'},status_code=403)
        response=await call_next(request)
        response.headers['Access-Control-Allow-Origin']=raw
        response.headers['Vary']='Origin'
        if 'access-control-allow-credentials' in response.headers: del response.headers['access-control-allow-credentials']
        return response

    app.include_router(auth_router);app.include_router(project_router)
    app.include_router(ingestion_router)
    app.include_router(analytics_router)
    app.include_router(dashboard_router)

    @app.get('/sdk/frictionmap-sdk-1.0.0.js',include_in_schema=False)
    def browser_sdk():
        """Serve only the explicitly versioned build; never resolve user paths."""
        if not SDK_ARTIFACT.is_file():
            return JSONResponse({'detail':'Browser SDK has not been built'},status_code=404,
                                headers={'Access-Control-Allow-Origin':'*'})
        return FileResponse(SDK_ARTIFACT,media_type='application/javascript',
                            headers={'Access-Control-Allow-Origin':'*','X-Content-Type-Options':'nosniff'})

    @app.get('/health',tags=['health'],response_model=HealthView)
    def health():
        with app.state.db.connect() as db:
            version=schema_version(db)
        return {'status':'ok','service':'product-backend','schema_version':version}
    return app
