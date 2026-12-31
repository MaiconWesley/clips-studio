"""Login obrigatório do Clips Studio web (clips.mwms.com.br).

Um único administrador: e-mail em ADMIN_EMAIL (padrão mwm.maicon@gmail.com)
e senha em ADMIN_PASSWORD, configurada nas variáveis de ambiente do
Coolify — nunca no código. Sem ADMIN_PASSWORD o login fica bloqueado com
aviso claro (ninguém entra, nem o admin).

Sessão: cookie httpOnly assinado com HMAC-SHA256 (SESSION_SECRET, ou
derivado da senha do admin quando SESSION_SECRET não é definido).
Middleware ASGI puro: protege TODAS as rotas HTTP e WebSocket — páginas,
APIs, mídia, downloads e arquivos gerados. Público, só GET/POST /login.
"""

import hashlib
import hmac
import html
import os
import time
from urllib.parse import parse_qs

COOKIE = "clips_session"
SESSION_DAYS = 7
# Rate limit simples do login: por IP, janela deslizante em memória.
_MAX_ATTEMPTS = 10
_WINDOW_SECONDS = 300
_attempts: dict[str, list[float]] = {}


def admin_email() -> str:
    return os.environ.get("ADMIN_EMAIL", "mwm.maicon@gmail.com").strip().lower()


def _admin_password() -> str:
    return os.environ.get("ADMIN_PASSWORD", "")


def _secret() -> bytes:
    secret = os.environ.get("SESSION_SECRET", "") or _admin_password()
    return hashlib.sha256(("clips-studio:" + secret).encode()).digest()


def _sign(payload: str) -> str:
    return hmac.new(_secret(), payload.encode(), hashlib.sha256).hexdigest()


def make_session(email: str) -> str:
    exp = int(time.time()) + SESSION_DAYS * 86400
    payload = f"{email}|{exp}"
    return f"{payload}|{_sign(payload)}"


def valid_session(token: str) -> bool:
    if not _admin_password() or not token:
        return False
    parts = token.rsplit("|", 2)
    if len(parts) != 3:
        return False
    email, exp, sig = parts
    if email.lower() != admin_email():
        return False
    try:
        if int(exp) < time.time():
            return False
    except ValueError:
        return False
    return hmac.compare_digest(sig, _sign(f"{email}|{exp}"))


def check_credentials(email: str, password: str) -> bool:
    expected = _admin_password()
    if not expected:
        return False
    ok_email = hmac.compare_digest(email.strip().lower(), admin_email())
    ok_pass = hmac.compare_digest(password, expected)
    return ok_email and ok_pass


def _rate_limited(ip: str) -> bool:
    now = time.time()
    hits = [t for t in _attempts.get(ip, []) if now - t < _WINDOW_SECONDS]
    _attempts[ip] = hits
    return len(hits) >= _MAX_ATTEMPTS


def _record_failure(ip: str) -> None:
    _attempts.setdefault(ip, []).append(time.time())


def login_page(error: str = "") -> bytes:
    configured = bool(_admin_password())
    notice = ""
    if not configured:
        notice = (
            '<p class="err">Login ainda não configurado: defina '
            "<b>ADMIN_PASSWORD</b> nas variáveis de ambiente do Coolify "
            "e faça redeploy.</p>"
        )
    elif error:
        notice = f'<p class="err">{html.escape(error)}</p>'
    return f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Clips Studio — Entrar</title>
<style>
body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#12101d;
color:#f5f0e6;font-family:system-ui,sans-serif}}
.card{{width:min(92vw,380px);background:#1b172b;border:1px solid #ffffff22;
border-radius:16px;padding:32px;box-sizing:border-box}}
h1{{margin:0 0 4px;font-size:26px}} p.sub{{margin:0 0 24px;color:#b8b0c8}}
label{{display:block;font-size:14px;margin:14px 0 6px;color:#d8d2e6}}
input{{width:100%;box-sizing:border-box;padding:12px;border-radius:10px;
border:1px solid #ffffff33;background:#12101d;color:#fff;font-size:16px}}
button{{width:100%;margin-top:22px;padding:13px;border:0;border-radius:10px;
background:linear-gradient(90deg,#f5b301,#ff7a59);color:#1b1200;
font-size:16px;font-weight:700;cursor:pointer}}
button:disabled{{opacity:.5;cursor:not-allowed}}
.err{{background:#ff547022;border:1px solid #ff547066;border-radius:10px;
padding:10px 12px;font-size:14px}}
</style></head><body>
<form class="card" method="post" action="/login">
<h1>🎬 Clips Studio</h1><p class="sub">Entre para usar o processador de vídeos.</p>
{notice}
<label for="email">E-mail</label>
<input id="email" name="email" type="email" autocomplete="username" required>
<label for="password">Senha</label>
<input id="password" name="password" type="password"
 autocomplete="current-password" required>
<button type="submit" {'disabled' if not configured else ''}>Entrar</button>
</form></body></html>""".encode()


async def _send(send, status, body: bytes, content_type=b"text/html; charset=utf-8",
                extra_headers=None):
    headers = [(b"content-type", content_type),
               (b"content-length", str(len(body)).encode()),
               (b"cache-control", b"no-store")]
    headers += extra_headers or []
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": body})


def _cookie_value(headers, name: str) -> str:
    for key, value in headers:
        if key == b"cookie":
            for part in value.decode("latin-1").split(";"):
                k, _, v = part.strip().partition("=")
                if k == name:
                    return v
    return ""


class AuthMiddleware:
    """Nada passa sem sessão válida, exceto a própria tela de login."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        path = scope.get("path", "/")
        method = scope.get("method", "GET")

        if scope["type"] == "http" and path == "/login":
            if method == "GET":
                await _send(send, 200, login_page())
                return
            if method == "POST":
                await self._login(scope, receive, send)
                return
        if scope["type"] == "http" and path == "/logout" and method in ("GET", "POST"):
            await _send(send, 303, b"", extra_headers=[
                (b"location", b"/login"),
                (b"set-cookie", f"{COOKIE}=; Path=/; Max-Age=0; HttpOnly; "
                                 "SameSite=Lax".encode()),
            ])
            return

        if valid_session(_cookie_value(scope.get("headers", []), COOKIE)):
            await self.app(scope, receive, send)
            return

        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 4401})
            return
        accept = dict(scope.get("headers", [])).get(b"accept", b"").decode("latin-1")
        if method == "GET" and "text/html" in accept:
            await _send(send, 303, b"", extra_headers=[(b"location", b"/login")])
        else:
            await _send(send, 401, b'{"detail":"login necessario"}',
                        content_type=b"application/json")

    async def _login(self, scope, receive, send):
        ip = (scope.get("client") or ("?",))[0]
        if _rate_limited(ip):
            await _send(send, 429, login_page(
                "Muitas tentativas. Aguarde alguns minutos e tente de novo."))
            return
        body = b""
        while True:
            msg = await receive()
            body += msg.get("body", b"")
            if not msg.get("more_body"):
                break
            if len(body) > 8192:
                break
        form = parse_qs(body.decode("utf-8", "replace"))
        email = (form.get("email") or [""])[0]
        password = (form.get("password") or [""])[0]
        if not _admin_password():
            await _send(send, 503, login_page())
            return
        if not check_credentials(email, password):
            _record_failure(ip)
            await _send(send, 401, login_page("E-mail ou senha incorretos."))
            return
        _attempts.pop(ip, None)
        secure = os.environ.get("COOKIE_SECURE", "1") == "1"
        cookie = (f"{COOKIE}={make_session(admin_email())}; Path=/; "
                  f"Max-Age={SESSION_DAYS * 86400}; HttpOnly; SameSite=Lax"
                  + ("; Secure" if secure else ""))
        await _send(send, 303, b"", extra_headers=[
            (b"location", b"/"), (b"set-cookie", cookie.encode())])
