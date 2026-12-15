"""OpenSSL scrypt via hashlib; opaque random cookie tokens stored as digests."""
from collections import defaultdict,deque
import base64
import hashlib
import hmac
import secrets
import threading
import time
from fastapi import HTTPException,Request

COOKIE='fm_product_session'
CSRF_HEADER='X-CSRF-Token'


def digest(token): return hashlib.sha256(token.encode('ascii')).hexdigest()


def hash_password(password):
    salt=secrets.token_bytes(16)
    key=hashlib.scrypt(password.encode('utf-8'),salt=salt,n=16384,r=8,p=1,dklen=32,maxmem=67108864)
    return 'scrypt$16384$8$1$'+base64.urlsafe_b64encode(salt).decode()+'$'+base64.urlsafe_b64encode(key).decode()


def verify_password(password,encoded):
    try:
        kind,n,r,p,salt,key=encoded.split('$')
        if (kind,n,r,p)!=('scrypt','16384','8','1'): return False
        s=base64.b64decode(salt,altchars=b'-_',validate=True); expected=base64.b64decode(key,altchars=b'-_',validate=True)
        if len(s)!=16 or len(expected)!=32: return False
        actual=hashlib.scrypt(password.encode('utf-8'),salt=s,n=16384,r=8,p=1,dklen=32,maxmem=67108864)
        return hmac.compare_digest(actual,expected)
    except (ValueError,TypeError,UnicodeError): return False


class RateLimiter:
    """Single-process bounded per-client IP limiter; not distributed abuse protection."""
    def __init__(self,limit,window):
        self.limit=limit;self.window=window;self.entries=defaultdict(deque);self.lock=threading.Lock()
    def check(self,key):
        now=time.monotonic()
        with self.lock:
            # Bound memory without allowing a new IP to evict another live limit.
            for k in list(self.entries):
                while self.entries[k] and self.entries[k][0]<=now-self.window: self.entries[k].popleft()
                if not self.entries[k]: del self.entries[k]
            if key not in self.entries and len(self.entries)>=10000: raise HTTPException(429,'Too many requests')
            q=self.entries[key]
            if len(q)>=self.limit: raise HTTPException(429,'Too many requests')
            q.append(now)


def current_developer(request:Request,csrf=False):
    token=request.cookies.get(COOKIE)
    if not token or len(token)>128 or not token.isascii(): raise HTTPException(401,'Authentication required')
    now=int(time.time())
    with request.app.state.db.connect() as db:
        row=db.execute('''SELECT d.id,d.email,d.status,s.csrf_hash FROM sessions s JOIN developers d ON d.id=s.developer_id
            WHERE s.token_hash=? AND s.revoked_at IS NULL AND s.expires_at>? AND d.status='active' ''',(digest(token),now)).fetchone()
    if not row: raise HTTPException(401,'Authentication required')
    if csrf:
        submitted=request.headers.get(CSRF_HEADER,'')
        try: valid=bool(submitted) and len(submitted)<=128 and submitted.isascii() and hmac.compare_digest(digest(submitted),row['csrf_hash'])
        except (ValueError,UnicodeError): valid=False
        if not valid: raise HTTPException(403,'CSRF verification failed')
        origin=request.headers.get('origin')
        if origin and origin not in request.app.state.settings.frontend_origins: raise HTTPException(403,'Origin not allowed')
    return dict(row)


def issue_token(): return secrets.token_urlsafe(32)
