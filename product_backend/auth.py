"""Developer account routes; tokens are never returned in JSON or logged."""
from .storage import IntegrityError
import time
from uuid import uuid4
from fastapi import APIRouter,HTTPException,Request,Response
from .schemas import Credentials,DeveloperView,LoginView,LogoutView
from .security import COOKIE,current_developer,digest,hash_password,issue_token,verify_password

router=APIRouter(prefix='/api/v1/auth',tags=['developer authentication'])


@router.post('/register',status_code=201,response_model=DeveloperView)
def register(payload:Credentials,request:Request):
    password_hash=hash_password(payload.password);developer_id=str(uuid4());now=int(time.time())
    try:
        with request.app.state.db.transaction() as db:
            db.execute('INSERT INTO developers VALUES (?,?,?,?,?)',(developer_id,payload.email,password_hash,now,'active'))
    except IntegrityError:
        raise HTTPException(409,'Account cannot be created') from None
    return {'id':developer_id,'email':payload.email,'email_verified':False,'status':'active'}


@router.post('/login',response_model=LoginView)
def login(payload:Credentials,request:Request,response:Response):
    with request.app.state.db.connect() as db:
        account=db.execute('SELECT * FROM developers WHERE email=?',(payload.email,)).fetchone()
    expected=account['password_hash'] if account else request.app.state.dummy_hash
    valid=verify_password(payload.password,expected)
    if not valid or not account or account['status']!='active': raise HTTPException(401,'Invalid credentials')
    token=issue_token();csrf=issue_token();now=int(time.time());expires=now+request.app.state.settings.session_seconds
    with request.app.state.db.transaction() as db:
        active=db.execute('SELECT COUNT(*) FROM sessions WHERE developer_id=? AND revoked_at IS NULL AND expires_at>?',(account['id'],now)).fetchone()[0]
        if active>=10: raise HTTPException(429,'Too many active sessions')
        db.execute('INSERT INTO sessions VALUES (?,?,?,?,?,?,NULL)',(str(uuid4()),account['id'],digest(token),digest(csrf),now,expires))
    response.set_cookie(COOKIE,token,max_age=request.app.state.settings.session_seconds,httponly=True,
        secure=request.app.state.settings.environment=='production',samesite='strict',path='/')
    # CSRF token alone does not authenticate; keep it in client memory and out of logs.
    return {'developer':{'id':account['id'],'email':account['email'],'email_verified':False,'status':'active'},'csrf_token':csrf,'expires_at':expires}


@router.get('/me',response_model=DeveloperView)
def me(request:Request):
    user=current_developer(request)
    return {'id':user['id'],'email':user['email'],'email_verified':False,'status':user['status']}


@router.post('/logout',response_model=LogoutView)
def logout(request:Request,response:Response):
    current_developer(request,csrf=True)
    with request.app.state.db.transaction() as db:
        db.execute('UPDATE sessions SET revoked_at=? WHERE token_hash=?',(int(time.time()),digest(request.cookies[COOKIE])))
    response.delete_cookie(COOKIE,path='/',secure=request.app.state.settings.environment=='production',httponly=True,samesite='strict')
    return {'logged_out':True}
