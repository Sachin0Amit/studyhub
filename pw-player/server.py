#!/usr/bin/env python3
"""Local PW lecture player server.

Serves a tiny hls.js player and a same-origin HLS relay that signs assets with
PW's official API.  The relay rewrites playlists so every segment/key reference
stays on http://localhost:<port>, which avoids CORS and token expiry issues.

Run:  python3 server.py --port 8765
"""
import argparse
import base64
import json
import mimetypes
import os
import re
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import requests

API_BASES = [
    'https://api.penpencil.xyz',
    'https://api.penpencil.co',
]
TOKEN_ENDPOINT = 'https://api.studyaura.online/api/penpencil/v3/oauth/exchange-token'
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36')
RANDOM_ID = 'pw_player_local_0001'
DEFAULT_RENDITION = '720'
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FOLDER_RE = re.compile(r'^[A-Za-z0-9_-]{8,80}$')
URI_RE = re.compile(r'URI="([^"]+)"')
TOKEN_FILES = ('_tokens_valid.txt', '_tokens_all.txt', '_exchange_token.txt',
               '_exchange_token2.txt', '_tokens24.txt', 'tokens.txt',
               '/home/sachin/.cache/pw_excel/_tokens_valid.txt')


def jwt_exp(token):
    try:
        p = str(token).split('.')[1]
        p += '=' * (-len(p) % 4)
        d = json.loads(base64.urlsafe_b64decode(p))
        return float(d.get('exp') or 0)
    except Exception:
        return 0.0


class TokenManager:
    """Pool of valid guest tokens loaded from local files and rotated on 429/auth errors."""

    def __init__(self, base_dir):
        self.lock = threading.Lock()
        self.base_dir = base_dir
        self.tokens = []          # list of [token, exp]
        self.seen = set()
        self.cooling = {}         # token -> unix time when usable again
        self.idx = 0
        self.last_reload = 0.0
        self._reload(force=True)

    def _read_candidates(self):
        candidates = []
        cache_path = os.path.join(self.base_dir, 'token_cache.json')
        if os.path.exists(cache_path):
            try:
                j = json.loads(open(cache_path, encoding='utf-8').read())
                if isinstance(j, dict) and j.get('token'):
                    candidates.append(j['token'])
            except Exception:
                pass
        for name in TOKEN_FILES:
            path = os.path.join(self.base_dir, name)
            if not os.path.exists(path):
                continue
            try:
                raw = open(path, encoding='utf-8').read()
            except Exception:
                continue
            for ln in raw.splitlines():
                ln = ln.strip()
                if ln and not ln.startswith('#'):
                    candidates.append(ln)
        return candidates

    def _reload(self, force=False):
        now = time.time()
        with self.lock:
            if not force and now - self.last_reload < 5.0:
                return
            self.last_reload = now
            for tok in self._read_candidates():
                if tok in self.seen:
                    continue
                exp = jwt_exp(tok)
                if exp > now + 60:
                    self.seen.add(tok)
                    self.tokens.append([tok, exp])
            kept = []
            for tok, exp in self.tokens:
                if exp > now + 60:
                    kept.append([tok, exp])
                else:
                    self.cooling.pop(tok, None)
            self.tokens = sorted(kept, key=lambda x: x[1], reverse=True)
            live = {t for t, _ in self.tokens}
            self.cooling = {t: until for t, until in self.cooling.items() if t in live}

    def _add_token(self, tok):
        exp = jwt_exp(tok)
        if exp <= time.time() + 60:
            return False
        with self.lock:
            self.seen.add(tok)
            if not any(t == tok for t, _ in self.tokens):
                self.tokens.append([tok, exp])
                self.tokens.sort(key=lambda x: x[1], reverse=True)
        try:
            cache_path = os.path.join(self.base_dir, 'token_cache.json')
            with open(cache_path, 'w') as f:
                json.dump({'token': tok, 'exp': exp}, f)
            pool_path = os.path.join(self.base_dir, '_tokens_valid.txt')
            existing = set()
            if os.path.exists(pool_path):
                existing = {ln.strip() for ln in open(pool_path, encoding='utf-8') if ln.strip()}
            if tok not in existing:
                with open(pool_path, 'a') as f:
                    f.write(tok + '\n')
        except Exception:
            pass
        return True

    def _mint(self):
        headers = {
            'User-Agent': UA,
            'Accept': 'application/json, text/plain, */*',
            'client-id': '5eb393ee95fab7468a79d189',
            'client-version': '1.0.0',
            'client-type': 'WEB',
            'randomId': 'pw_player_%d' % time.time_ns(),
            'organizationid': '5eb393ee95fab7468a79d189',
            'Origin': 'https://studyaura.online',
            'Referer': 'https://studyaura.online/',
        }
        for attempt in range(2):
            try:
                r = requests.get(TOKEN_ENDPOINT, headers=headers, timeout=20)
                if r.status_code == 200:
                    j = r.json()
                    data = j.get('data') if isinstance(j, dict) else {}
                    tok = (data or {}).get('access_token') or j.get('access_token')
                    if tok and self._add_token(tok):
                        return tok
                elif r.status_code == 429:
                    time.sleep(1.5 + attempt)
            except Exception:
                time.sleep(0.5)
        return ''

    def get(self, max_wait=15.0):
        deadline = time.time() + max_wait
        while True:
            self._reload()
            now = time.time()
            with self.lock:
                n = len(self.tokens)
                if n:
                    for k in range(n):
                        i = (self.idx + k) % n
                        tok, exp = self.tokens[i]
                        if exp > now + 60 and self.cooling.get(tok, 0) <= now:
                            self.idx = (i + 1) % n
                            return tok
                    wake = min(self.cooling.get(t, now) for t, _ in self.tokens)
                else:
                    wake = 0.0
                    n = 0
            if n == 0:
                tok = self._mint()
                if tok:
                    return tok
                if time.time() >= deadline:
                    return ''
                time.sleep(0.5)
                continue
            if time.time() >= deadline:
                return ''
            time.sleep(max(0.05, min(wake - time.time(), 1.0, max(0.0, deadline - time.time()))))

    def cooldown(self, tok, seconds):
        with self.lock:
            self.cooling[tok] = max(self.cooling.get(tok, 0.0), time.time() + seconds)

    def invalidate(self, tok):
        self.cooldown(tok, 600)

    def count(self):
        self._reload()
        now = time.time()
        with self.lock:
            active = sum(1 for t, e in self.tokens
                         if e > now + 60 and self.cooling.get(t, 0) <= now)
            return len(self.tokens), active

    def status(self):
        total, active = self.count()
        now = time.time()
        with self.lock:
            ttl = max((e - now for _, e in self.tokens), default=0.0)
        return {'tokens_total': total, 'tokens_active': active,
                'token_expires_in': max(0, int(ttl))}


TOKENS = TokenManager(BASE_DIR)


def pw_headers(token, range_header=None):
    h = {
        'User-Agent': UA,
        'Accept': '*/*',
        'client-id': '5eb393ee95fab7468a79d189',
        'client-version': '5.2.1',
        'client-type': 'WEB',
        'randomId': RANDOM_ID,
        'organizationid': '5eb393ee95fab7468a79d189',
        'Authorization': 'Bearer ' + token,
        'Origin': 'https://www.pw.live',
        'Referer': 'https://www.pw.live/',
    }
    if range_header:
        h['Range'] = range_header
    return h


def fake_upstream_response(code, body, content_type='application/json'):
    r = requests.Response()
    r.status_code = code
    r.headers['Content-Type'] = content_type
    r._content = body
    return r


def upstream_get(video_key, key, range_header=None):
    """Fetch a signed PW asset, rotating tokens/hosts on 429 or auth refusal."""
    errors = []
    for attempt in range(10):
        tok = TOKENS.get(max_wait=5.0)
        if not tok:
            time.sleep(0.2)
            continue
        base = API_BASES[attempt % len(API_BASES)]
        params = {'videoKey': video_key, 'key': key, 'authorization': tok}
        try:
            r = requests.get(base + '/v1/videos/get-hls-key', params=params,
                             headers=pw_headers(tok, range_header),
                             stream=True, timeout=(10, 45))
        except Exception as e:
            errors.append(f'{type(e).__name__}: {str(e)[:100]}')
            time.sleep(0.3 + 0.2 * min(attempt, 4))
            continue
        if r.status_code in (200, 206):
            return r
        if r.status_code in (401, 403, 429):
            try:
                body = r.raw.read(4096) if r.raw is not None else r.content
            except Exception:
                body = b''
            ctype = r.headers.get('Content-Type', '') or 'application/octet-stream'
            low = (body or b'').lower()
            try:
                r.close()
            except Exception:
                pass
            if r.status_code == 403 and (b'accessdenied' in low or b'nosuchkey' in low):
                # Genuine CloudFront refusal for this rendition; let the player
                # try the next lower rendition instead of retrying tokens.
                return fake_upstream_response(403, body, ctype or 'application/xml')
            if r.status_code == 429:
                TOKENS.cooldown(tok, 30)
            elif r.status_code == 401:
                TOKENS.invalidate(tok)
            else:
                if (b'unauthor' in low or b'json' in ctype.lower().encode()
                        or (body or b'').lstrip().startswith(b'{')):
                    TOKENS.cooldown(tok, 60)
                else:
                    return fake_upstream_response(403, body, ctype)
            errors.append(f'HTTP {r.status_code} from {base}')
            continue
        # Any other upstream status (e.g. 500): read a bounded body and return it.
        try:
            body = r.raw.read(65536) if r.raw is not None else r.content
        except Exception:
            body = b''
        ctype = r.headers.get('Content-Type', '') or 'application/octet-stream'
        try:
            r.close()
        except Exception:
            pass
        return fake_upstream_response(r.status_code, body or b'', ctype)
    raise RuntimeError('PW signer failed after retries: ' + '; '.join(errors[-3:]))


def rewrite_ref(ref, folder, rendition):
    raw = str(ref or '').strip()
    if not raw:
        return raw
    if raw.startswith('http://') or raw.startswith('https://'):
        q = urllib.parse.urlsplit(raw).query
        params = urllib.parse.parse_qs(q)
        key = (params.get('key') or [''])[0]
        if key:
            return f'/hls/{urllib.parse.quote(folder, safe="")}/{urllib.parse.quote(key, safe="/")}'
        return raw
    raw = raw.lstrip('/')
    if '/' not in raw:
        raw = f'{rendition}/{raw}'
    return f'/hls/{urllib.parse.quote(folder, safe="")}/{urllib.parse.quote(raw, safe="/")}'


def rewrite_playlist(text, folder, rendition):
    out = []
    for line in text.splitlines():
        s = line.strip()
        if not s:
            out.append(line)
            continue
        if s.startswith('#'):
            out.append(URI_RE.sub(lambda m: f'URI="{rewrite_ref(m.group(1), folder, rendition)}"', line))
        else:
            out.append(rewrite_ref(s, folder, rendition))
    return '\n'.join(out) + '\n'


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, fmt, *args):
        # Keep logs quiet unless there is an error.
        if args and str(args[0]).startswith(('4', '5')):
            sys.stderr.write('%s - %s\n' % (self.address_string(), fmt % args))

    def cors(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, HEAD, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Range, Content-Type, Accept')
        self.send_header('Access-Control-Expose-Headers', 'Content-Length, Content-Range, Accept-Ranges')

    def send_bytes(self, code, body, content_type='text/plain; charset=utf-8', extra=None):
        self.send_response(code)
        self.cors()
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        if extra:
            for k, v in extra.items():
                self.send_header(k, v)
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    def send_static(self, name, content_type):
        path = os.path.join(BASE_DIR, name)
        if not os.path.exists(path):
            self.send_bytes(404, b'not found')
            return
        data = open(path, 'rb').read()
        self.send_bytes(200, data, content_type)

    def do_OPTIONS(self):
        self.send_response(204)
        self.cors()
        self.send_header('Content-Length', '0')
        self.end_headers()

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        parsed = urllib.parse.urlsplit(self.path)
        path = urllib.parse.unquote(parsed.path)
        if path in ('/', '/index.html'):
            self.send_response(302)
            self.send_header('Location', '/player.html')
            self.send_header('Content-Length', '0')
            self.end_headers()
            return
        if path == '/player.html':
            self.send_static('player.html', 'text/html; charset=utf-8')
            return
        if path == '/hls.min.js':
            self.send_static('hls.min.js', 'application/javascript; charset=utf-8')
            return
        if path == '/health':
            info = {'ok': True}
            info.update(TOKENS.status())
            body = json.dumps(info).encode()
            self.send_bytes(200, body, 'application/json')
            return
        if path == '/favicon.ico':
            self.send_bytes(204, b'')
            return
        if path.startswith('/hls/'):
            self.handle_hls(path[len('/hls/'):])
            return
        self.send_bytes(404, b'not found')

    def handle_hls(self, tail):
        if '/' not in tail:
            self.send_bytes(400, b'bad hls path')
            return
        folder, rest = tail.split('/', 1)
        rest = rest.strip('/')
        if not FOLDER_RE.match(folder) or not rest or '..' in rest:
            self.send_bytes(400, b'bad hls path')
            return
        parts = rest.split('/')
        rendition = DEFAULT_RENDITION
        if len(parts) >= 2 and parts[0].isdigit():
            rendition = parts[0]
        upstream_key = rest
        if rest == 'main.m3u8' or rest == 'master.m3u8':
            upstream_key = f'{rendition}/{rest}'
        is_playlist = rest.endswith('.m3u8')
        range_header = self.headers.get('Range')
        try:
            r = upstream_get(folder, upstream_key,
                             None if is_playlist else range_header)
        except Exception as e:
            self.send_bytes(502, f'upstream error: {e}'.encode(), 'text/plain; charset=utf-8')
            return
        try:
            if is_playlist:
                if r.status_code not in (200, 206):
                    body = b''
                    try:
                        body = r.raw.read(2048)
                    except Exception:
                        pass
                    self.send_bytes(r.status_code if r.status_code >= 400 else 502, body or b'playlist error')
                    return
                text = r.content.decode('utf-8', 'replace')
                if not text.lstrip().startswith('#EXTM3U'):
                    self.send_bytes(502, b'upstream did not return an HLS playlist')
                    return
                body = rewrite_playlist(text, folder, rendition).encode('utf-8')
                self.send_bytes(200, body, 'application/vnd.apple.mpegurl',
                                {'Cache-Control': 'no-store'})
                return
            # Binary asset (segment or AES key): stream it through.
            headers = {}
            for h in ('Content-Type', 'Content-Length', 'Content-Range', 'Accept-Ranges'):
                v = r.headers.get(h)
                if v:
                    headers[h] = v
            self.send_response(r.status_code)
            self.cors()
            ctype = r.headers.get('Content-Type') or 'application/octet-stream'
            self.send_header('Content-Type', ctype)
            clen = r.headers.get('Content-Length')
            if clen:
                self.send_header('Content-Length', clen)
            cr = r.headers.get('Content-Range')
            if cr:
                self.send_header('Content-Range', cr)
            ar = r.headers.get('Accept-Ranges')
            if ar:
                self.send_header('Accept-Ranges', ar)
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            if self.command == 'HEAD':
                r.close()
                return
            for chunk in r.iter_content(chunk_size=64 * 1024):
                if chunk:
                    try:
                        self.wfile.write(chunk)
                    except (BrokenPipeError, ConnectionResetError):
                        break
        finally:
            try:
                r.close()
            except Exception:
                pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', type=int, default=8765)
    ap.add_argument('--host', default='127.0.0.1')
    args = ap.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    server.daemon_threads = True
    print(f'PW player listening on http://localhost:{args.port}/player.html', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
