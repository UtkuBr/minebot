#!/usr/bin/env python3
"""
MineBot web sitesi giriş sayfası (yalnızca Python standart kütüphanesi).

Tek bir şifre ekranı gösterir; doğru şifre girilince /staj/ adresine (MineBot) yönlendirir.
nginx, /staj/ altındaki her istekte `auth_request` ile bu servise oturumu sorar.

- Şifreler scrypt ile özetlenmiş saklanır, düz metin tutulmaz.
- Aynı IP'den üst üste 5 hatalı denemede 15 dakika kilit; her yeni kilitte süre iki katına çıkar.
- Oturum çerezi imzalıdır, HttpOnly ve Secure'dur; 12 saat geçerlidir (HTTPS gerekir).

Komutlar:
  python3 giris.py ekle --ad isim      (şifre gizli sorulur)
  python3 giris.py liste
  python3 giris.py sil --ad isim
  python3 giris.py calistir
"""
from __future__ import annotations

import argparse
import base64
import getpass
import hashlib
import hmac
import html
import json
import os
import secrets
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

CONF_DIR = Path(os.environ.get("GIRIS_AYAR", Path(__file__).parent / "ayar"))
USERS_FILE = CONF_DIR / "users.json"
SECRET_FILE = CONF_DIR / "secret.key"
HOST = "127.0.0.1"
PORT = int(os.environ.get("GIRIS_PORT", "8600"))
COOKIE = "minebot_oturum"
CLEAR_COOKIE = f"{COOKIE}=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Lax"

HEDEF = "/staj/"
SESSION_SECONDS = 12 * 3600

IP_WINDOW, IP_MAX_FAILS, IP_BASE_LOCK, IP_MAX_LOCK = 15 * 60, 5, 15 * 60, 24 * 3600
GLOBAL_WINDOW, GLOBAL_MAX_FAILS, GLOBAL_LOCK = 10 * 60, 100, 10 * 60

_lock = threading.Lock()
_fails: dict[str, list[float]] = {}
_locked_until: dict[str, float] = {}
_lock_count: dict[str, int] = {}
_global_fails: list[float] = []
_global_locked_until = 0.0


# ─────────────────────────── şifre ve oturum ───────────────────────────

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return "scrypt$" + base64.b64encode(salt).decode() + "$" + base64.b64encode(digest).decode()


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt_b64, digest_b64 = stored.split("$")
        salt, expected = base64.b64decode(salt_b64), base64.b64decode(digest_b64)
    except ValueError:
        return False
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return hmac.compare_digest(digest, expected)


def load_users() -> list[dict]:
    if not USERS_FILE.exists():
        return []
    return json.loads(USERS_FILE.read_text(encoding="utf-8"))


def save_users(users: list[dict]) -> None:
    CONF_DIR.mkdir(parents=True, exist_ok=True)
    tmp = USERS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(users, indent=2, ensure_ascii=False), encoding="utf-8")
    os.chmod(tmp, 0o640)
    tmp.replace(USERS_FILE)


def secret_key() -> bytes:
    if not SECRET_FILE.exists():
        CONF_DIR.mkdir(parents=True, exist_ok=True)
        SECRET_FILE.write_bytes(secrets.token_bytes(32))
        os.chmod(SECRET_FILE, 0o600)
    return SECRET_FILE.read_bytes()


def make_session(label: str) -> str:
    payload = json.dumps({"l": label, "e": int(time.time()) + SESSION_SECONDS}).encode()
    body = base64.urlsafe_b64encode(payload).decode().rstrip("=")
    sig = hmac.new(secret_key(), body.encode(), hashlib.sha256).hexdigest()
    return f"{body}.{sig}"


def read_session(token: str | None) -> dict | None:
    if not token or "." not in token:
        return None
    body, sig = token.rsplit(".", 1)
    expected = hmac.new(secret_key(), body.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        data = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    except ValueError:
        return None
    if data.get("e", 0) < time.time():
        return None
    # Şifresi silinen kullanıcının oturumu da geçersiz olsun
    if not any(u["label"] == data.get("l") for u in load_users()):
        return None
    return data


# ─────────────────────────── kaba kuvvet koruması ───────────────────────────

def lock_remaining(ip: str) -> int:
    now = time.time()
    with _lock:
        until = max(_locked_until.get(ip, 0.0), _global_locked_until)
    return max(0, int(until - now))


def register_failure(ip: str) -> None:
    global _global_locked_until
    now = time.time()
    with _lock:
        recent = [t for t in _fails.get(ip, []) if now - t < IP_WINDOW] + [now]
        _fails[ip] = recent
        if len(recent) >= IP_MAX_FAILS:
            count = _lock_count.get(ip, 0)
            _locked_until[ip] = now + min(IP_BASE_LOCK * (2 ** count), IP_MAX_LOCK)
            _lock_count[ip] = count + 1
            _fails[ip] = []
        _global_fails[:] = [t for t in _global_fails if now - t < GLOBAL_WINDOW] + [now]
        if len(_global_fails) >= GLOBAL_MAX_FAILS:
            _global_locked_until = now + GLOBAL_LOCK
            _global_fails.clear()


def register_success(ip: str) -> None:
    with _lock:
        _fails.pop(ip, None)
        _lock_count.pop(ip, None)


def log(event: str, ip: str, extra: str = "") -> None:
    print(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} {event} ip={ip} {extra}".rstrip(), flush=True)


# ─────────────────────────── sayfalar ───────────────────────────

PAGE_CSS = """
:root { --bg:#f6f4ef; --card:#fbfaf7; --ink:#2f3133; --muted:#7c7f84; --line:#dcd9d2; --field:#ffffff; --accent:#4a4d52; --err:#9b3b3b; }
* { box-sizing:border-box; }
html, body { height:100%; }
body { margin:0; background:var(--bg); color:var(--ink); font:15px/1.5 "Segoe UI", system-ui, -apple-system, sans-serif;
       display:flex; align-items:center; justify-content:center; padding:16px; }
.card { width:100%; max-width:360px; background:var(--card); border:1px solid var(--line); border-radius:14px; padding:34px 28px 28px; }
h1 { margin:0 0 6px; font-size:19px; font-weight:600; }
.login h1 { text-align:center; text-transform:uppercase; letter-spacing:.08em; font-size:18px; }
.login p.sub { text-align:center; }
p.sub { margin:0 0 22px; color:var(--muted); font-size:14px; }
.pw { position:relative; }
.pw input { width:100%; padding:12px 46px 12px 14px; font-size:15px; border:1px solid var(--line); border-radius:9px; background:var(--field); color:var(--ink); outline:none; }
.pw input:focus { border-color:var(--accent); }
.pw .eye { position:absolute; right:6px; top:50%; transform:translateY(-50%); width:36px; height:36px; margin:0; padding:0;
           display:flex; align-items:center; justify-content:center; background:transparent; border:0; border-radius:7px; color:var(--muted); cursor:pointer; }
.pw .eye:hover { background:#f0eee9; color:var(--ink); }
.pw .eye svg { width:20px; height:20px; }
.note { margin:18px 0 0; padding-top:14px; border-top:1px solid var(--line); color:var(--muted); font-size:12px; line-height:1.5; text-align:center; }
button { font-family:inherit; width:100%; margin-top:12px; padding:12px; font-size:15px; font-weight:600; border:0; border-radius:9px; background:var(--accent); color:#fff; cursor:pointer; }
button:hover { background:#3a3d41; }
.msg { margin:14px 0 0; font-size:13.5px; color:var(--err); min-height:1em; }
"""


def page(title: str, body: str) -> bytes:
    return (
        "<!doctype html><html lang='tr'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        f"<meta name='robots' content='noindex, nofollow'><title>{html.escape(title)}</title>"
        f"<style>{PAGE_CSS}</style></head><body>{body}</body></html>"
    ).encode("utf-8")


EYE_OPEN = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
            '<path d="M1 12s4-7 11-7 11 7 11 7-4 7-11 7S1 12 1 12z"/><circle cx="12" cy="12" r="3"/></svg>')
EYE_CLOSED = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
              '<path d="M17.94 17.94A10.07 10.07 0 0 1 12 19c-7 0-11-7-11-7a18.45 18.45 0 0 1 5.06-5.94"/>'
              '<path d="M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 7 11 7a18.5 18.5 0 0 1-2.16 3.19"/>'
              '<path d="M14.12 14.12a3 3 0 1 1-4.24-4.24"/><line x1="1" y1="1" x2="23" y2="23"/></svg>')


def login_page(message: str = "") -> bytes:
    return page("Giriş", f"""
<form class="card login" method="post" action="/giris" autocomplete="off">
  <h1>Hoş Geldiniz</h1>
  <p class="sub">Lütfen size verilen şifreyi giriniz.</p>
  <div class="pw">
    <input type="password" id="sifre" name="sifre" placeholder="Şifre" aria-label="Şifre" required autofocus maxlength="200">
    <button type="button" class="eye" id="goz" aria-label="Şifreyi göster" title="Şifreyi göster">{EYE_OPEN}</button>
  </div>
  <button type="submit">Giriş</button>
  <p class="msg">{html.escape(message)}</p>
  <p class="note">Güvenlik nedeniyle üst üste 5 hatalı denemeden sonra giriş 15 dakika süreyle kilitlenir;
  sonraki her 5 hatalı denemede bu süre katlanarak artar. Tüm giriş denemeleri kayıt altına alınmaktadır.</p>
</form>
<script>
  const alan = document.getElementById("sifre"), goz = document.getElementById("goz");
  goz.addEventListener("click", () => {{
    const gizli = alan.type === "password";
    alan.type = gizli ? "text" : "password";
    goz.innerHTML = gizli ? {json.dumps(EYE_CLOSED)} : {json.dumps(EYE_OPEN)};
    goz.setAttribute("aria-label", gizli ? "Şifreyi gizle" : "Şifreyi göster");
    goz.title = goz.getAttribute("aria-label");
    alan.focus();
  }});
</script>""")


# ─────────────────────────── HTTP sunucusu ───────────────────────────

class Handler(BaseHTTPRequestHandler):
    server_version = "gate"
    sys_version = ""

    def client_ip(self) -> str:
        # nginx gerçek IP'yi X-Real-IP başlığıyla iletir
        return self.headers.get("X-Real-IP") or self.client_address[0]

    def cookie(self) -> str | None:
        for part in (self.headers.get("Cookie") or "").split(";"):
            name, _, value = part.strip().partition("=")
            if name == COOKIE:
                return value
        return None

    def send(self, status: int, body: bytes = b"", headers: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def redirect(self, location: str, headers: dict | None = None) -> None:
        self.send(303, b"", {"Location": location, **(headers or {})})

    def do_HEAD(self) -> None:
        self.do_GET()

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        session = read_session(self.cookie())

        if path == "/_giris/yetki":
            self.send(204 if session else 401)
            return
        if path == "/":
            self.send(200, login_page(), {"Set-Cookie": CLEAR_COOKIE})
            return
        if path == "/cikis":
            self.redirect("/", {"Set-Cookie": CLEAR_COOKIE})
            return
        self.redirect("/")

    def do_POST(self) -> None:
        if urlsplit(self.path).path != "/giris":
            self.send(405)
            return
        ip = self.client_ip()
        remaining = lock_remaining(ip)
        if remaining:
            log("LOCKED", ip)
            self.send(429, login_page(f"Çok fazla hatalı deneme. Lütfen {remaining // 60 + 1} dakika sonra tekrar deneyin."),
                      {"Retry-After": str(remaining)})
            return

        length = min(int(self.headers.get("Content-Length") or 0), 4096)
        password = parse_qs(self.rfile.read(length).decode("utf-8", "replace")).get("sifre", [""])[0]

        match = None
        if password:
            for user in load_users():
                if verify_password(password, user["hash"]):
                    match = user
                    break

        if not match:
            register_failure(ip)
            log("FAIL", ip)
            time.sleep(1.0)
            self.send(401, login_page("Şifre hatalı."))
            return

        register_success(ip)
        log("OK", ip, f"ad={match['label']}")
        token = make_session(match["label"])
        self.redirect(HEDEF, {
            "Set-Cookie": f"{COOKIE}={token}; Path=/; HttpOnly; Secure; SameSite=Lax"
        })

    def log_message(self, fmt: str, *args) -> None:  # erişim logunu nginx tutuyor
        pass


# ─────────────────────────── komut satırı ───────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="MineBot giriş sayfası")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("calistir")
    sub.add_parser("ekle").add_argument("--ad", required=True)
    sub.add_parser("liste")
    sub.add_parser("sil").add_argument("--ad", required=True)
    args = parser.parse_args()

    users = load_users()
    if args.cmd == "calistir":
        secret_key()
        print(f"giris {HOST}:{PORT}", flush=True)
        ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
    elif args.cmd == "ekle":
        password = getpass.getpass("Şifre: ")
        if len(password) < 8:
            sys.exit("Şifre en az 8 karakter olmalı.")
        kept = [u for u in users if u["label"] != args.ad]
        save_users([*kept, {"label": args.ad, "hash": hash_password(password)}])
        print(f"Eklendi: {args.ad}")
    elif args.cmd == "liste":
        for user in users:
            print(user["label"])
    elif args.cmd == "sil":
        kept = [u for u in users if u["label"] != args.ad]
        save_users(kept)
        print("Silindi." if len(kept) < len(users) else "Bulunamadı.")


if __name__ == "__main__":
    main()
