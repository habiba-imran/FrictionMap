"""Product app factory. No import-time database creation and no study integration."""
from fastapi import FastAPI,Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from .auth import router as auth_router
from .config import Settings
from .database import Database
from .projects import router as project_router
from .schemas import HealthView
from .security import RateLimiter,hash_password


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
    app=FastAPI(title='FrictionMap product foundation',version='0.1.0',debug=False)
    app.state.settings=settings;app.state.db=Database(settings.database);app.state.db.initialize()
    app.state.limiter=RateLimiter(settings.auth_attempts,settings.auth_window_seconds)
    app.state.dummy_hash=hash_password('dummy account timing value')
    app.add_middleware(BodyLimit,limit=settings.max_body_bytes)

    @app.middleware('http')
    async def security_headers(request:Request,call_next):
        if settings.environment=='production' and request.url.scheme!='https':
            return JSONResponse({'detail':'HTTPS required'},status_code=403)
        request_origin=request.headers.get('origin')
        if request.method in ('POST','PUT','PATCH','DELETE') and request_origin and request_origin not in settings.frontend_origins:
            return JSONResponse({'detail':'Origin not allowed'},status_code=403)
        if request.url.path in ('/api/v1/auth/register','/api/v1/auth/login') and request.method=='POST':
            try: app.state.limiter.check(request.client.host if request.client else 'unknown')
            except StarletteHTTPException: return JSONResponse({'detail':'Too many requests'},status_code=429)
        response=await call_next(request)
        response.headers['Cache-Control']='no-store'
        response.headers['X-Content-Type-Options']='nosniff'
        if settings.environment=='production': response.headers['Strict-Transport-Security']='max-age=31536000'
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request,exc):
        return JSONResponse({'detail':'Invalid request'},status_code=422)

    app.add_middleware(CORSMiddleware,allow_origins=list(settings.frontend_origins),allow_credentials=True,
                       allow_methods=['GET','POST','PATCH','PUT'],allow_headers=['Content-Type','X-CSRF-Token'])
    app.include_router(auth_router);app.include_router(project_router)

    @app.get('/health',tags=['health'],response_model=HealthView)
    def health(): return {'status':'ok','service':'product-backend','schema_version':1}
    return app
