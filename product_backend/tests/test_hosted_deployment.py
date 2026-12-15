"""Isolated hosted startup and inference checks; no model fitting."""
from dataclasses import replace
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from product_backend import hosted, product_prediction as prediction
from product_backend.config import Settings
from product_backend.security import RateLimiter


RENDER_ORIGIN='https://frictionmap-fixture.onrender.com'


@pytest.fixture
def render_app(tmp_path,monkeypatch):
    portal=tmp_path/'dist'; (portal/'assets').mkdir(parents=True)
    (portal/'index.html').write_text('<html>portal</html>',encoding='utf8')
    sdk=tmp_path/'sdk.js'; sdk.write_text('sdk fixture',encoding='utf8')
    settings=Settings(environment='production',database=tmp_path/'product.sqlite',
                      frontend_origins=(RENDER_ORIGIN,),render_free=True,canonical_origin=RENDER_ORIGIN)
    monkeypatch.setattr(hosted.Settings,'from_env',lambda:settings)
    monkeypatch.setattr(hosted,'PORTAL',portal); monkeypatch.setattr(hosted,'SDK_ARTIFACT',sdk)
    monkeypatch.setattr('product_backend.main.SDK_ARTIFACT',sdk)
    monkeypatch.setattr(hosted,'_verified_pipeline',lambda:object()); monkeypatch.setattr(hosted,'_training_ranges',lambda:{})
    for key,value in {'FRICTIONMAP_HOSTED_INFERENCE':'1','FRICTIONMAP_DB_MODE':'temporary',
                      'RENDER':'true','RENDER_SERVICE_TYPE':'web','RENDER_EXTERNAL_URL':RENDER_ORIGIN}.items():
        monkeypatch.setenv(key,value)
    monkeypatch.delenv('FRICTIONMAP_PERSISTENT_MOUNT',raising=False)
    return hosted.create_hosted_app()


def test_render_free_configuration_fails_closed(tmp_path,monkeypatch):
    monkeypatch.setenv('FRICTIONMAP_PRODUCT_ENV','production')
    monkeypatch.setenv('FRICTIONMAP_PRODUCT_TLS_MODE','render-free')
    monkeypatch.setenv('FRICTIONMAP_PRODUCT_DB',str(tmp_path/'test.sqlite'))
    monkeypatch.setenv('FRICTIONMAP_PRODUCT_FRONTEND_ORIGINS',RENDER_ORIGIN)
    monkeypatch.setenv('FRICTIONMAP_PRODUCT_CANONICAL_ORIGIN',RENDER_ORIGIN)
    settings=Settings.from_env()
    assert settings.render_free and not settings.proxy_mode
    for changes in ({'canonical_origin':'https://other.onrender.com'},
                    {'canonical_origin':'http://frictionmap-fixture.onrender.com'},
                    {'canonical_origin':'https://evil.example'},
                    {'trusted_proxies':('127.0.0.1',)}, {'environment':'test'}):
        with pytest.raises(ValueError): replace(settings,**changes)


def test_render_free_requires_platform_context_and_temporary_storage(render_app,monkeypatch):
    monkeypatch.setenv('RENDER_EXTERNAL_URL','https://other.onrender.com')
    with pytest.raises(ValueError,match='matching Render'): hosted.create_hosted_app()
    monkeypatch.setenv('RENDER_EXTERNAL_URL',RENDER_ORIGIN)
    monkeypatch.setenv('FRICTIONMAP_DB_MODE','persistent')
    with pytest.raises(ValueError,match='matching Render'): hosted.create_hosted_app()


def test_render_free_uvicorn_disables_forwarded_headers(render_app,monkeypatch):
    from product_backend import hosted_run
    captured={}
    monkeypatch.setattr(hosted_run.uvicorn,'run',lambda *args,**kwargs: captured.update(kwargs))
    hosted_run.run()
    assert captured['proxy_headers'] is False and captured['forwarded_allow_ips']=='' and captured['workers']==1


def test_render_free_auth_origins_cookie_and_sdk(render_app):
    payload={'email':'demo@example.test','password':'fictional-password-123'}
    with TestClient(render_app,base_url=RENDER_ORIGIN) as client:
        assert client.get('/readyz').json()=={'status':'ready'}
        assert client.get('/sdk/frictionmap-sdk-1.0.0.js').text=='sdk fixture'
        assert client.get('/api',headers={'accept':'text/html'}).status_code==404
        assert client.get('/',headers={'host':'attacker.example'}).status_code==400
        assert client.post('/api/v1/auth/register',json=payload,headers={'origin':'https://attacker.example'}).status_code==403
        assert client.post('/api/v1/auth/register',json=payload,headers={'origin':RENDER_ORIGIN}).status_code==201
        login=client.post('/api/v1/auth/login',json=payload,headers={'origin':RENDER_ORIGIN,'x-forwarded-proto':'http','x-forwarded-for':'1.2.3.4'})
        assert login.status_code==200
        cookie=login.headers['set-cookie'].lower()
        assert 'secure' in cookie and 'httponly' in cookie and 'samesite=strict' in cookie
        assert client.get('/api/v1/auth/me').status_code==200
        project={'name':'QA fixture','website_url':'https://client.example.test'}
        assert client.post('/api/v1/projects',json=project,headers={'origin':RENDER_ORIGIN}).status_code==403
        headers={'origin':RENDER_ORIGIN,'x-csrf-token':login.json()['csrf_token']}
        assert client.post('/api/v1/projects',json=project,headers=headers).status_code==201
        headers['origin']='https://attacker.example'
        assert client.post('/api/v1/projects',json=project,headers=headers).status_code==403


def test_render_free_rate_limits_ignore_client_and_forwarded_headers(render_app):
    render_app.state.limiter=RateLimiter(2,60)
    render_app.state.public_limiter=RateLimiter(2,60)
    with TestClient(render_app,base_url=RENDER_ORIGIN,client=('192.0.2.1',1234)) as one, \
         TestClient(render_app,base_url=RENDER_ORIGIN,client=('192.0.2.2',1234)) as two:
        payload={'email':'nobody@example.test','password':'fictional-password-123'}
        for client,addr in ((one,'10.0.0.1'),(two,'10.0.0.2')):
            assert client.post('/api/v1/auth/login',json=payload,headers={'x-forwarded-for':addr}).status_code==401
        assert two.post('/api/v1/auth/login',json=payload,headers={'x-forwarded-for':'10.0.0.3'}).status_code==429
        for client,addr in ((one,'10.0.0.1'),(two,'10.0.0.2')):
            assert client.get('/api/v1/sdk/fake/config',headers={'origin':'https://client.example.test','x-forwarded-for':addr}).status_code==403
        assert two.get('/api/v1/sdk/fake/config',headers={'origin':'https://client.example.test','x-forwarded-for':'10.0.0.3'}).status_code==429


def test_hosted_prediction_matches_research_loader(monkeypatch):
    features={'duration_ms':10000,'click_count':4,'keypress_count':0}
    prediction._verified_pipeline.cache_clear(); prediction._training_ranges.cache_clear()
    monkeypatch.delenv('FRICTIONMAP_HOSTED_INFERENCE',raising=False)
    original=prediction.predict_product(features,True,'completed')
    ranges=prediction._training_ranges()
    prediction._verified_pipeline.cache_clear(); prediction._training_ranges.cache_clear()
    monkeypatch.setenv('FRICTIONMAP_HOSTED_INFERENCE','1')
    assert prediction.predict_product(features,True,'completed')==original
    assert prediction._training_ranges()==ranges
    prediction._verified_pipeline.cache_clear(); prediction._training_ranges.cache_clear()


def test_hosted_inference_rejects_altered_artifact(tmp_path,monkeypatch):
    prediction._verified_pipeline.cache_clear()
    monkeypatch.setenv('FRICTIONMAP_HOSTED_INFERENCE','1')
    bad=tmp_path/'model.joblib'; bad.write_bytes(b'not trusted')
    monkeypatch.setattr(prediction,'MODEL',bad)
    with pytest.raises(ValueError,match='hash mismatch'): prediction._verified_pipeline()
    prediction._verified_pipeline.cache_clear()


def test_proxy_configuration_requires_narrow_trust(tmp_path):
    s=Settings(environment='production',database=tmp_path/'x.sqlite',frontend_origins=('https://portal.example.test',),proxy_mode=True,trusted_proxies=('127.0.0.1',))
    with pytest.raises(ValueError,match='Wildcard'): replace(s,trusted_proxies=('0.0.0.0/0',))
    with pytest.raises(ValueError,match='trusted proxies'): replace(s,trusted_proxies=())
    with pytest.raises(ValueError,match='Invalid trusted proxy'): replace(s,trusted_proxies=('*',))


def test_forwarded_scheme_is_ignored_from_untrusted_peer(tmp_path):
    settings=Settings(environment='production',database=tmp_path/'hosted.sqlite',frontend_origins=('https://portal.example.test',),proxy_mode=True,trusted_proxies=('127.0.0.1',))
    app=ProxyHeadersMiddleware(hosted.create_app(settings),trusted_hosts=['127.0.0.1'])
    with TestClient(app,base_url='http://portal.example.test',client=('192.0.2.25',1234)) as client:
        assert client.get('/health',headers={'x-forwarded-proto':'https'}).status_code==403
    with TestClient(app,base_url='http://portal.example.test',client=('127.0.0.1',1234)) as client:
        assert client.get('/health',headers={'x-forwarded-proto':'https'}).status_code==200


def test_hosted_routes_readiness_and_no_private_file_exposure(tmp_path,monkeypatch):
    portal=tmp_path/'dist'; assets=portal/'assets';assets.mkdir(parents=True)
    (portal/'index.html').write_text('<html>portal</html>',encoding='utf8')
    (assets/'app.js').write_text('app',encoding='utf8')
    sdk=tmp_path/'sdk.js';sdk.write_text('sdk',encoding='utf8')
    settings=Settings(environment='production',database=tmp_path/'hosted.sqlite',frontend_origins=('https://portal.example.test',),proxy_mode=True,trusted_proxies=('127.0.0.1',))
    monkeypatch.setattr(hosted.Settings,'from_env',lambda: settings)
    monkeypatch.setattr(hosted,'PORTAL',portal);monkeypatch.setattr(hosted,'SDK_ARTIFACT',sdk)
    monkeypatch.setattr(hosted,'_verified_pipeline',lambda:object());monkeypatch.setattr(hosted,'_training_ranges',lambda:{})
    monkeypatch.setenv('FRICTIONMAP_HOSTED_INFERENCE','1');monkeypatch.setenv('FRICTIONMAP_DB_MODE','temporary')
    app=hosted.create_hosted_app()
    with TestClient(app,base_url='https://portal.example.test') as client:
        assert client.get('/readyz').json()=={'status':'ready'}
        home=client.get('/')
        assert 'portal' in home.text
        assert home.headers['referrer-policy']=='no-referrer'
        assert home.headers['x-frame-options']=='DENY'
        assert client.get('/assets/app.js').text=='app'
        assert client.get('/api/v1/not-real',headers={'accept':'text/html'}).status_code==404
        assert client.get('/api',headers={'accept':'text/html'}).status_code==404
        assert client.get('/config.py',headers={'accept':'text/html'}).status_code==404
        assert client.get('/projects',headers={'accept':'text/html'}).status_code==200
        assert client.get('/api/v1/projects').status_code==401
        assert client.get('/',headers={'host':'evil.example'}).status_code==400
        sdk.unlink()
        assert client.get('/readyz').status_code==503
