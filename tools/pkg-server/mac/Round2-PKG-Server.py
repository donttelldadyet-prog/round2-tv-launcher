#!/usr/bin/env python3
# Round2 PKG server - Mac version (owner 29 Dec 2026 2:24am: "do 2 now" - the D-Link router's own HTTP File Service is broken
# (port 8021 refuses connections, firmware 1.07R), so the Mac shares the router drive's PKGs with the PS4s instead).
# Same job and same links as the Windows Round2-PKG-Server.ps1 1.5, so the control centre and the PS4 helper need no change:
#   - reads every .pkg in the folders listed in pkg-folders.txt (default: the router drive /Volumes/share/sda1), sub-folders too:
#     title, title id, content id, game / patch / DLC, version, firmware needed, size (re-checked every 2 min - new files show up);
#   - shares them on the shop Wi-Fi: /f/<code>/<id>/<name> (the file, byte ranges) and /j/<code>/<id>.json (the "reference
#     package" the PS4's download manager wants for games) - the secret code in pkg-token.txt keeps guests out;
#   - tells the booking engine its address and list every 30 s on change / every 10 min (action pkglap, needs the staff code);
#   - keeps the Mac awake (caffeinate) while a PS4 is downloading and 30 min after.
# 1.6-mac (owner 29 Dec 3:12am: "an easier way to transfer the file from computer or mac to the hd in the router … drag and drop …
#   make it auto rename as well"): drop PKGs on the page – they are copied to the router drive (no Finder free-space refusal) and
#   named "<Title> - Base|Patch|Backport (FW x+)|DLC vN - CUSAxxxxx.pkg" from what is inside the file (backport + firmware from the
#   original name); "Tidy names" renames messy names already on the drive the same way.
# Page (this Mac only): http://localhost:8890/   Start: double-click "Start Round2 PKG server.command".
# Python 3 standard library only.
import hashlib, json, os, re, socket, struct, subprocess, sys, tempfile, threading, time, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = '1.6.3-mac'
PORT = 8890
ENGINE = 'https://round2-book.donttelldadyet.workers.dev/gm'
HERE = os.path.dirname(os.path.abspath(__file__))
CFG = os.path.join(HERE, 'pkg-folders.txt')
TOKF = os.path.join(HERE, 'pkg-token.txt')
STAFF = os.path.join(HERE, 'pkg-staff.txt')
ROOMSF = os.path.join(HERE, 'pkg-rooms.txt')
DEFAULT_FOLDER = '/Volumes/share/sda1'

L = threading.Lock()
folders, pkgs, scanned_at = [], [], ''
active, last_dl, served = 0, 0.0, 0
uploading = 0
xf = {}            # (ip, id) -> transfer
recent, logs = [], []
trace = []   # 1.6.3: every file request (who, range, how it ended) - /api/trace + pkg-trace.log, for Kai's stalled downloads
push_note = 'not sent yet'
rooms = {}


def log(s):
    line = time.strftime('%H:%M:%S') + '  ' + s
    print(line, flush=True)
    with L:
        logs.append(line); del logs[:-200]


def mb(b): return '%.2f GB' % (b / 1073741824) if b >= 1 << 30 else '%d MB' % (b / 1048576)


def dur(s): return '%d s' % s if s < 90 else '%.1f min' % (s / 60) if s < 5400 else '%.1f h' % (s / 3600)


def read_text(p):
    try:
        with open(p, encoding='utf-8') as f: return f.read().strip()
    except OSError: return ''


def load_rooms():
    rooms.clear()
    for l in read_text(ROOMSF).splitlines():
        a = l.replace('=', ' ').split()
        if len(a) >= 2 and not l.lstrip().startswith('#'): rooms[a[0]] = a[1]


def room_label(ip):   # 1.6.2 (owner 4:01am: room name before the address) "Vale (192.168.0.242)"
    r = rooms.get(ip)
    return '%s (%s)' % (r, ip) if r else ip


def learn_rooms():   # 1.6.2: each PS4's address from the engine (its own reports), every 10 min - no list to keep by hand
    st = read_text(STAFF)
    if not st: return
    with tempfile.NamedTemporaryFile('w', delete=False, suffix='.txt', encoding='utf-8') as t: t.write(st); sp = t.name
    try:
        out = subprocess.run(['curl', '-s', '-m', '30', '--data-urlencode', 'staff@' + sp, '--data-urlencode', 'action=ps4list', ENGINE], capture_output=True, text=True, timeout=45).stdout
        j = json.loads(out or '{}')
        for p in j.get('list') or []:
            ip, rm = ((p.get('wifi') or {}).get('ip') or ''), p.get('room') or ''
            if ip and rm: rooms[ip] = rm[:1].upper() + rm[1:]
    except Exception: pass
    finally:
        try: os.unlink(sp)
        except OSError: pass


def load_folders():
    global folders
    fs = [l.strip() for l in read_text(CFG).splitlines() if l.strip()]
    if not fs: fs = [DEFAULT_FOLDER]; save_folders(fs)
    folders = list(dict.fromkeys(fs))


def save_folders(fs):
    with open(CFG, 'w', encoding='utf-8') as f: f.write('\n'.join(fs) + '\n')


def token():
    t = read_text(TOKF)
    if len(t) < 16:
        t = os.urandom(12).hex()
        with open(TOKF, 'w') as f: f.write(t + '\n')
    return t


TOKEN = ''


# ---------- reading a PKG (same as the Windows server) ----------
def read_pkg(p):
    k = {'id': hashlib.sha1(p.lower().encode()).hexdigest()[:16], 'path': p, 'name': os.path.basename(p), 'size': 0, 'mtime': 0,
         'cid': None, 'tid': None, 'title': None, 'cat': None, 'appver': None, 'ver': None, 'fw': None, 'err': None}
    try:
        st = os.stat(p); k['size'], k['mtime'] = st.st_size, int(st.st_mtime)
        with open(p, 'rb') as f:
            h = f.read(0x100)
            if h[:4] != b'\x7fCNT': raise ValueError('not a PS4 package')
            n, tab = struct.unpack('>I', h[0x10:0x14])[0], struct.unpack('>I', h[0x18:0x1c])[0]
            k['cid'] = h[0x40:0x64].split(b'\0')[0].decode('ascii', 'replace')
            if len(k['cid']) >= 16: k['tid'] = k['cid'][7:16]
            if not 0 < n <= 20000: raise ValueError('odd entry table')
            f.seek(tab); t = f.read(n * 32)
            for i in range(n):
                if struct.unpack('>I', t[i * 32:i * 32 + 4])[0] != 0x1000: continue
                off, sz = struct.unpack('>II', t[i * 32 + 16:i * 32 + 24])
                if not 20 <= sz <= 1 << 20: break
                f.seek(off); s = f.read(sz)
                if s[:4] != b'\0PSF': break
                kt, dt, ne = struct.unpack('<III', s[8:20])
                for j in range(ne):
                    e = 20 + j * 16
                    if e + 16 > len(s): break
                    ko, fmt, ln, _mx, do = struct.unpack('<HHIII', s[e:e + 16])
                    key = s[kt + ko:s.index(b'\0', kt + ko)].decode('ascii', 'replace'); at = dt + do
                    if fmt == 0x404:
                        v = struct.unpack('<I', s[at:at + 4])[0]
                        if key == 'SYSTEM_VER': k['fw'] = '%x.%02x' % ((v >> 24) & 0xff, (v >> 16) & 0xff)
                        continue
                    val = s[at:at + ln].split(b'\0')[0].decode('utf-8', 'replace')
                    if key == 'TITLE': k['title'] = val
                    elif key == 'CATEGORY': k['cat'] = val
                    elif key == 'APP_VER': k['appver'] = val
                    elif key == 'VERSION': k['ver'] = val
                    elif key == 'TITLE_ID' and not k['tid']: k['tid'] = val
                break
        k['cat'] = k['cat'] or '?'
    except Exception as e:
        k['err'] = str(e)[:120]
    return k


def walk(d, out, depth=0):
    if depth > 8: return
    try:
        for e in os.scandir(d):
            if e.name.startswith(('.', '$')) or e.name == 'System Volume Information': continue
            if e.is_dir(follow_symlinks=False): walk(e.path, out, depth + 1)
            elif e.name.lower().endswith('.pkg'): out.append(e.path)
    except OSError: pass


def scan(quiet=False):
    global pkgs, scanned_at
    files = []
    for d in folders:
        if os.path.isdir(d): walk(d, files)
    with L: old = {p['path']: p for p in pkgs}
    nw = []
    for f in sorted(files):
        try: st = os.stat(f)
        except OSError: continue
        o = old.get(f)
        nw.append(o if o and o['size'] == st.st_size and o['mtime'] == int(st.st_mtime) else read_pkg(f))
    changed = [p['path'] for p in nw] != [p['path'] for p in pkgs]
    with L: pkgs = nw; scanned_at = time.strftime('%H:%M:%S')
    if changed or not quiet: log('scanned %d folder(s): %d PKG file(s)' % (len(folders), len(nw)))


def rescanner():
    while True:
        time.sleep(120)
        try: scan(quiet=True)
        except Exception as e: log('scan failed: %s' % e)


# ---------- names (1.6-mac) ----------
_BAD = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
NICE = re.compile(r' - (Base|Patch|Backport|DLC)\b.* - [A-Z]{4}\d{5}( \(\d+\))?\.pkg$')


def _ver(v):
    if not v: return ''
    a = v.split('.')
    try: return 'v%d.%s' % (int(a[0]), a[1] if len(a) > 1 else '00')
    except ValueError: return 'v' + v


def nice_name(k, orig=''):
    """<Title> - Base v1.00 - CUSA12345.pkg / - Patch v1.02 - / - Backport v1.02 (FW 5.05+) - / - DLC - (DLC: its own title)"""
    base = os.path.splitext(os.path.basename(orig))[0]
    if k.get('err') or not k.get('tid'):
        return (_BAD.sub(' ', base).strip() or 'file') + '.pkg'
    t = (k.get('title') or base).replace('\u00ae', '').replace('\u2122', '').replace('\u00a9', '')
    t = re.sub(r'\s+', ' ', _BAD.sub(' ', t)).strip().rstrip('.')[:80] or k['tid']
    cat, low = k.get('cat'), orig.lower()
    if cat == 'ac': return '%s - DLC - %s.pkg' % (t, k['tid'])
    v = _ver(k.get('appver') or k.get('ver'))
    if cat == 'gp' and 'backport' in low:
        m = re.search(r'backport[^0-9]*\[?(\d{1,2}\.\d{2})', low) or re.search(r'\[(\d{1,2}\.\d{2})', low) or re.search(r'fw ?(\d{1,2}\.\d{2})', low)
        return '%s - Backport %s%s - %s.pkg' % (t, v, ' (FW %s+)' % m.group(1) if m else '', k['tid'])
    kind = 'Base' if cat == 'gd' else 'Patch' if cat == 'gp' else (cat or 'PKG')
    return '%s - %s %s - %s.pkg' % (t, kind, v, k['tid'])


def free_name(d, name, size=None, skip=None):
    """name in folder d that isn't taken; (name, same) – same = an identical-size file already has that name"""
    stem, ext = os.path.splitext(name); cand, i = name, 2
    while True:
        p = os.path.join(d, cand)
        if not os.path.exists(p) or (skip and os.path.samefile(p, skip)): return cand, False
        if size is not None and os.path.getsize(p) == size: return cand, True
        cand = '%s (%d)%s' % (stem, i, ext); i += 1


def tidy():
    out = []
    with L: ps = list(pkgs)
    for p in ps:
        if NICE.search(p['name']) or p['err'] or not p['tid']: continue
        d = os.path.dirname(p['path']); want = nice_name(p, p['name'])
        if want == p['name']: continue
        nm, same = free_name(d, want, p['size'], skip=p['path'])
        if same: out.append([p['name'], 'left as it is - same file as ' + nm]); continue
        try: os.rename(p['path'], os.path.join(d, nm)); out.append([p['name'], nm]); log('renamed %s -> %s' % (p['name'], nm))
        except OSError as e: out.append([p['name'], 'NOT renamed: %s' % e])
    if out: scan(quiet=True)
    return out


# ---------- addresses ----------
def best_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.connect(('192.168.0.1', 9)); ip = s.getsockname()[0]; s.close(); return ip
    except OSError: return ''


# ---------- transfers ----------
class Xfer:
    def __init__(self, who, room, name, size):
        self.who, self.room, self.name, self.size = who, room, name, size
        self.done = self.last_log_done = 0; self.start = self.last_byte = self.last_log = time.time(); self.fin = False; self.conns = 0; self.rs = []

    def add(self, a, b):   # [a, b) sent; returns bytes new
        before = self.done; rs = self.rs; i = 0
        while i < len(rs) and rs[i][1] < a: i += 1
        na, nb, j = a, b, i
        while j < len(rs) and rs[j][0] <= nb: na = min(na, rs[j][0]); nb = max(nb, rs[j][1]); j += 1
        rs[i:j] = [[na, nb]]; self.done = sum(r[1] - r[0] for r in rs); return self.done - before


def dl_list():
    now = time.time()
    with L:
        return [{'room': x.room, 'name': x.name, 'size': x.size, 'done': x.done, 'fin': x.fin, 'mbs': round(x.done / max(1, x.last_byte - x.start) / 1048576, 1),
                 'conns': x.conns, 'idle': int(now - x.last_byte)} for x in xf.values()]


def finished(x, ok):
    secs = max(1, x.last_byte - x.start)
    with L:
        recent.insert(0, {'room': x.room, 'name': x.name, 'size': x.size, 'done': x.done, 'ok': ok, 'secs': int(secs),
                          'mbs': round(x.done / secs / 1048576, 1), 'end': time.strftime('%d %b %H:%M', time.localtime(x.last_byte))}); del recent[40:]


def ticker():
    while True:
        time.sleep(30)
        lines, now = [], time.time()
        with L: items = list(xf.items())
        for key, x in items:
            if x.fin:
                if now - x.last_byte > 120:
                    with L: xf.pop(key, None)
                continue
            idle = now - x.last_byte
            # 1.6.1 (owner 3:58am: "the 99% is stuck"): the PS4 never asks for every last byte of a PKG (it stopped at ~99.9% on A Way
            # Out and Wolf Among Us while the PS4 said finished) – 99%+ sent and quiet for a minute with no connection open = finished
            if x.conns <= 0 and idle > 60 and x.done >= x.size * 0.99:
                pct = 100.0 * x.done / max(1, x.size); x.fin = True; x.done = max(x.done, x.size); finished(x, True)
                lines.append('%s finished %s (%s - the PS4 stopped asking at %.2f%%)' % (x.room, x.name[:60], mb(x.size), pct))
                continue
            if idle > 600:
                finished(x, False); lines.append('%s stopped %s at %d%% (%s of %s) - nothing asked for 10 min' % (x.room, x.name[:60], 100 * x.done // max(1, x.size), mb(x.done), mb(x.size)))
                with L: xf.pop(key, None)
                continue
            rate = (x.done - x.last_log_done) / max(1, now - x.last_log)
            if x.done == x.last_log_done and idle > 60: continue
            left = ' - about %s left' % dur((x.size - x.done) / rate) if rate > 1024 else ''
            lines.append('%s - %s: %s of %s (%d%%) - %.1f MB/s%s' % (x.room, x.name[:60], mb(x.done), mb(x.size), 100 * x.done // max(1, x.size), rate / 1048576, left))
            x.last_log, x.last_log_done = now, x.done
        for l in lines: log(l)


def keep_awake():   # caffeinate while PS4s download and 30 min after
    proc = None
    while True:
        busy = active > 0 or uploading > 0 or time.time() - last_dl < 1800
        if busy and (proc is None or proc.poll() is not None):
            try: proc = subprocess.Popen(['caffeinate', '-i', '-s'])
            except OSError: proc = None
        elif not busy and proc is not None and proc.poll() is None:
            proc.terminate(); proc = None
        time.sleep(30)


# ---------- telling the engine ----------
def push_json():
    with L: ps = list(pkgs)
    return json.dumps({'v': VERSION, 'ip': best_ip(), 'port': PORT, 'token': TOKEN, 'dl': dl_list(), 'folders': folders,
                       'pkgs': [{'id': p['id'], 'name': p['name'], 'dir': os.path.dirname(p['path']), 'size': p['size'], 'cid': p['cid'], 'tid': p['tid'],
                                 'title': p['title'], 'cat': p['cat'], 'appver': p['appver'], 'ver': p['ver'], 'fw': p['fw']} for p in ps if not p['err'] and p['tid']]},
                      separators=(',', ':'), ensure_ascii=False)


_last_pushed, _last_push_at = '', 0.0


def pusher():
    global push_note, _last_pushed, _last_push_at
    learned = 0.0
    while True:
        if time.time() - learned > 600: learned = time.time(); learn_rooms()
        try:
            st, js = read_text(STAFF), push_json()
            if not st: push_note = 'add the staff code on this page so the control centre sees your files'
            elif js != _last_pushed or time.time() - _last_push_at >= 600:
                with tempfile.NamedTemporaryFile('w', delete=False, suffix='.json', encoding='utf-8') as t: t.write(js); tp = t.name
                with tempfile.NamedTemporaryFile('w', delete=False, suffix='.txt', encoding='utf-8') as t: t.write(st); sp = t.name
                try:   # curl (the Mac's own) - avoids Python certificate problems on some Macs
                    r = subprocess.run(['curl', '-s', '-m', '40', '--data-urlencode', 'staff@' + sp, '--data-urlencode', 'action=pkglap',
                                        '--data-urlencode', 'data@' + tp, '--data-urlencode', 'active=%d' % active, '--data-urlencode', 'servedMB=%d' % (served >> 20), ENGINE],
                                       capture_output=True, text=True, timeout=60).stdout
                finally:
                    for x in (tp, sp):
                        try: os.unlink(x)
                        except OSError: pass
                if '"ok":true' in r: _last_pushed, _last_push_at = js, time.time(); push_note = 'control centre up to date (%s)' % time.strftime('%H:%M')
                else: push_note = 'the engine said: ' + (r or 'nothing')[:120]
        except Exception as e:
            push_note = "couldn't reach the engine: %s" % e
        time.sleep(30)


def pick():
    try:
        r = subprocess.run(['osascript', '-e', 'POSIX path of (choose folder with prompt "Round2: pick a folder or drive with PS4 PKG files")'], capture_output=True, text=True, timeout=600)
        p = r.stdout.strip().rstrip('/')
        return p or None
    except Exception: return None


def list_json():
    with L: ps = list(pkgs)
    ip = best_ip()
    return {'ok': True, 'push': push_note, 'staff': bool(read_text(STAFF)), 'v': VERSION, 'port': PORT, 'token': TOKEN, 'active': active, 'servedMB': served >> 20,
            'dl': dl_list(), 'scanned': scanned_at, 'ips': [{'ip': ip, 'nic': 'Wi-Fi/LAN'}] if ip else [],
            'folders': [{'path': f, 'there': os.path.isdir(f)} for f in folders],
            'pkgs': [dict({k: p[k] for k in ('id', 'name', 'path', 'size', 'cid', 'tid', 'title', 'cat', 'appver', 'ver', 'fw', 'err')},
                          url='/f/%s/%s/%s' % (TOKEN, p['id'], urllib.parse.quote(p['name']))) for p in ps]}


def live_json():
    with L: rc, lg = list(recent), logs[-60:]
    return {'ok': True, 'v': VERSION, 'push': push_note, 'active': active, 'servedMB': served >> 20, 'dl': dl_list(), 'recent': rc, 'log': lg}


PAGE = """<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'><title>Round2 PKG server (Mac)</title>
<style>body{font:15px system-ui;margin:20px;background:#111;color:#eee}button,input,select{font:inherit;padding:6px 12px;margin:2px}td{padding:3px 8px;border-bottom:1px solid #333}.g{color:#8f8}.p{color:#8cf}.a{color:#fc8}.e{color:#f88}pre{color:#aaa;font-size:12px;white-space:pre-wrap}
#drop{border:2px dashed #555;border-radius:12px;padding:22px;text-align:center;margin:14px 0;color:#bbb}#drop.on{border-color:#8f8;background:#132313;color:#fff}
.bar{height:8px;background:#333;border-radius:4px;overflow:hidden;width:260px;display:inline-block;vertical-align:middle}.bar i{display:block;height:100%;background:#8f8;width:0}</style>
<h2>Round2 PKG server (Mac)</h2><p>Keep this running (and the Terminal window open). Send games from the control centre (staff.round2.sg &rsaquo; PS4 games).</p>
<div id=k></div>
<div id=drop><b>Drop PKG files here</b> (or <label style="text-decoration:underline;cursor:pointer">choose files<input id=pf type=file accept=.pkg multiple hidden></label>)<br>
They are copied to <select id=to></select> and named like <i>A Way Out - Base v1.00 - CUSA08004.pkg</i>. Keep this page open until they're done.<div id=up></div></div>
<div id=f></div><button onclick="go('/api/pick')">+ Add folder or drive</button> <button onclick="go('/api/scan')">Scan again</button> <button onclick="tidy()">Tidy names</button><div id=l></div><h3>Log</h3><pre id=g></pre>
<script>function mb(b){return b>=1073741824?(b/1073741824).toFixed(2)+' GB':Math.round(b/1048576)+' MB'}
function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
function dl(a){if(!a||!a.length)return '<h3>Sending now</h3><p>Nothing right now.</p>';return '<h3>Sending now</h3><table>'+a.map(x=>'<tr><td>'+esc(x.room)+'</td><td>'+esc(x.name)+'</td><td>'+mb(x.done)+' of '+mb(x.size)+'</td><td><b>'+Math.floor(100*x.done/Math.max(1,x.size))+'%</b></td><td>'+(x.fin?'<span class=g>finished</span>':x.idle>60?'<span class=a>waiting '+x.idle+' s</span>':x.mbs+' MB/s')+'</td></tr>').join('')+'</table>'}
function go(u){fetch(u).then(r=>r.json()).then(show)}function rm(p){fetch('/api/remove',{method:'POST',body:p}).then(r=>r.json()).then(show)}
function stf(){fetch('/api/staff',{method:'POST',body:document.getElementById('sc').value}).then(r=>r.json()).then(show)}
function tidy(){if(!confirm('Rename the messy PKG names in the shared folders to "Title - Base/Patch/Backport/DLC vN - CUSA…"?'))return;fetch('/api/tidy',{method:'POST'}).then(r=>r.json()).then(j=>{show(j);alert(j.renamed.length?j.renamed.map(x=>x[0]+'  →  '+x[1]).join('\\n'):'Nothing to rename - all names are tidy.')})}
var tov=null;function show(j){document.getElementById('k').innerHTML='<p>Control centre: '+esc(j.push)+'</p>'+(j.staff?'':'<p>Staff code: <input id=sc type=password> <button onclick=stf()>Save</button></p>');
var to=document.getElementById('to'),here=j.folders.filter(f=>f.there),cur=to.value;to.innerHTML=here.length?here.map(f=>'<option>'+esc(f.path)+'</option>').join(''):'<option value="">(router drive not connected)</option>';if(cur)to.value=cur;
document.getElementById('f').innerHTML='<h3>Folders</h3>'+j.folders.map(f=>'<div>'+esc(f.path)+(f.there?'':' <span class=e>(not connected - open smb://192.168.0.1 in Finder)</span>')+' <button onclick=\\'rm('+esc(JSON.stringify(f.path))+')\\'>remove</button></div>').join('')+'<p>Shared at '+j.ips.map(i=>esc(i.ip)).join(', ')+' port '+j.port+' &middot; sent '+j.servedMB+' MB &middot; checked '+esc(j.scanned)+'</p>'+dl(j.dl);
var c={gd:'g',gp:'p',ac:'a'},n={gd:'Game',gp:'Patch',ac:'DLC'};document.getElementById('l').innerHTML='<h3>'+j.pkgs.length+' PKG files</h3><table>'+j.pkgs.map(p=>'<tr><td class='+(p.err?'e':c[p.cat]||'')+'>'+(p.err?'unreadable':n[p.cat]||esc(p.cat))+'</td><td>'+esc(p.title||p.name)+'</td><td>'+esc(p.tid)+'</td><td>'+esc(p.appver||p.ver)+'</td><td>FW '+esc(p.fw||'?')+'</td><td>'+(p.size/1073741824).toFixed(2)+' GB</td><td>'+esc(p.name)+'</td></tr>').join('')+'</table>'}
var q=[],busy=false,rows=0;function add(files){for(const f of files){if(!/\\.pkg$/i.test(f.name)){note(f.name,'skipped - not a .pkg','e');continue}q.push(f)}next()}
function note(n,t,c){var d=document.createElement('div');d.innerHTML=esc(n)+' - <span class='+(c||'')+'>'+esc(t)+'</span>';document.getElementById('up').appendChild(d);return d}
function next(){if(busy||!q.length)return;busy=true;var f=q.shift(),id='u'+(rows++),d=note(f.name,'starting');d.innerHTML=esc(f.name)+' <span class=bar><i id='+id+'></i></span> <span id='+id+'t>0%</span>';
var x=new XMLHttpRequest(),t0=Date.now();x.open('POST','/api/upload?name='+encodeURIComponent(f.name)+'&to='+encodeURIComponent(document.getElementById('to').value));
x.upload.onprogress=e=>{if(!e.lengthComputable)return;var p=e.loaded/e.total,s=(Date.now()-t0)/1000;document.getElementById(id).style.width=(100*p)+'%';document.getElementById(id+'t').textContent=Math.floor(100*p)+'% · '+mb(e.loaded)+' of '+mb(e.total)+' · '+(e.loaded/1048576/Math.max(1,s)).toFixed(1)+' MB/s'+(p>=1?' · checking…':'')};
x.onload=()=>{var j={};try{j=JSON.parse(x.responseText)}catch(e){}d.innerHTML=esc(f.name)+' → '+(j.ok?'<span class=g>'+esc(j.name)+(j.dup?' (already there - not copied again)':'')+'</span>':'<span class=e>'+esc(j.error||('failed '+x.status))+'</span>');busy=false;go('/api/list');next()};
x.onerror=()=>{d.innerHTML=esc(f.name)+' → <span class=e>copy failed (is the server still running?)</span>';busy=false;next()};x.send(f)}
var dz=document.getElementById('drop');['dragenter','dragover'].forEach(e=>document.addEventListener(e,v=>{v.preventDefault();dz.classList.add('on')}));['dragleave','drop'].forEach(e=>document.addEventListener(e,v=>{v.preventDefault();if(e=='drop'||!v.relatedTarget)dz.classList.remove('on')}));
document.addEventListener('drop',v=>add(v.dataTransfer.files));document.getElementById('pf').onchange=v=>{add(v.target.files);v.target.value=''};
window.onbeforeunload=()=>busy||q.length?'Copies are still running':undefined;
function lv(){fetch('/api/live').then(r=>r.json()).then(j=>{document.getElementById('g').textContent=j.log.join('\\n')})}
go('/api/list');setInterval(()=>go('/api/list'),5000);lv();setInterval(lv,5000)</script>"""


class H(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    server_version = 'Round2PKG/' + VERSION

    def log_message(self, *a): pass

    def send(self, code, typ, body=b'', extra=None):
        self.send_response(code)
        self.send_header('Content-Type', typ); self.send_header('Content-Length', str(len(body)))
        self.send_header('Access-Control-Allow-Origin', '*'); self.send_header('Access-Control-Allow-Private-Network', 'true')
        self.send_header('Cache-Control', 'no-store'); self.send_header('Connection', 'close')
        for k, v in (extra or {}).items(): self.send_header(k, v)
        self.end_headers()
        if body and self.command != 'HEAD': self.wfile.write(body)
        self.close_connection = True

    def sj(self, o): self.send(200, 'application/json', json.dumps(o, ensure_ascii=False).encode())

    def do_OPTIONS(self): self.send(204, 'text/plain')

    def do_HEAD(self): self.do_GET()

    def do_POST(self): self.do_GET()

    def find(self, seg_id):
        with L:
            for p in pkgs:
                if p['id'] == seg_id: return p
        return None

    def do_GET(self):
        path = self.path
        seg = path.split('?')[0].split('/')
        if path.startswith('/f/'): return self.file(seg)
        if path.startswith('/j/'): return self.manifest(seg)
        if self.client_address[0] not in ('127.0.0.1', '::1'): return self.send(403, 'text/plain', b'this Mac only')
        if path.startswith('/api/upload') and self.command == 'POST': return self.upload()
        body = ''
        if self.command == 'POST':
            n = int(self.headers.get('Content-Length') or 0)
            if 0 < n < 1 << 16: body = self.rfile.read(n).decode('utf-8', 'replace')
        q = urllib.parse.unquote(path.split('?', 1)[1]) if '?' in path else ''
        route = path.split('?')[0]
        if route == '/api/staff':
            k = body.strip()
            if k.startswith('code='): k = urllib.parse.unquote(k[5:])
            if 0 < len(k) < 200:
                with open(STAFF, 'w', encoding='utf-8') as f: f.write(k)
                os.chmod(STAFF, 0o600); push_now()
            return self.sj(list_json())
        if route == '/api/live': return self.sj(live_json())
        if route == '/api/trace':
            with L: t = list(trace)
            return self.sj({'ok': True, 'trace': t[-200:]})
        if route == '/api/tidy' and self.command == 'POST': return self.sj(dict(list_json(), renamed=tidy()))
        if route == '/api/list': return self.sj(list_json())
        if route == '/api/scan': scan(); return self.sj(list_json())
        if route in ('/api/pick', '/api/add', '/api/remove'):
            f = pick() if route == '/api/pick' else (body or q).strip()
            if f and f.startswith('path='): f = f[5:]
            if route == '/api/remove':
                if f in folders: folders.remove(f); save_folders(folders); scan()
            elif f and os.path.isdir(f) and f not in folders: folders.append(f); save_folders(folders); scan()
            return self.sj(list_json())
        if route in ('/', '/index.html'): return self.send(200, 'text/html; charset=utf-8', PAGE.encode())
        self.send(404, 'text/plain', b'not found')

    def upload(self):   # 1.6-mac: a PKG dropped on the page -> the router drive, named from what's inside
        global uploading
        qs = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        orig = os.path.basename(qs.get('name', [''])[0]) or 'upload.pkg'; dest = qs.get('to', [''])[0]
        if dest not in folders: dest = next((f for f in folders if os.path.isdir(f)), '')
        if not dest or not os.path.isdir(dest): return self.sj({'ok': False, 'error': 'the router drive is not connected - open smb://192.168.0.1 in Finder'})
        try: n = int(self.headers.get('Content-Length') or 0)
        except ValueError: n = 0
        if n <= 0: return self.sj({'ok': False, 'error': 'empty file'})
        tmp = os.path.join(dest, '.r2up-%s.part' % os.urandom(4).hex()); got = 0; t0 = time.time()
        with L: uploading += 1
        log('copying %s (%s) to %s' % (orig, mb(n), dest))
        try:
            with open(tmp, 'wb') as f:
                while got < n:
                    b = self.rfile.read(min(1 << 20, n - got))
                    if not b: break
                    f.write(b); got += len(b)
        except OSError as e:
            got = -1; err = str(e)
        finally:
            with L: uploading -= 1
        if got != n:
            try: os.remove(tmp)
            except OSError: pass
            log('copy of %s stopped (%s)' % (orig, err if got < 0 else '%s of %s' % (mb(got), mb(n))))
            return self.sj({'ok': False, 'error': 'copy stopped' + (': ' + err if got < 0 else ' at %s of %s' % (mb(got), mb(n)))})
        k = read_pkg(tmp)
        if k['err']:
            try: os.remove(tmp)
            except OSError: pass
            return self.sj({'ok': False, 'error': '%s is not a PS4 package (%s) - not kept' % (orig, k['err'])})
        name, same = free_name(dest, nice_name(k, orig), n)
        if same:
            os.remove(tmp); log('%s is already on the drive as %s - copy dropped' % (orig, name))
            return self.sj({'ok': True, 'name': name, 'dup': True})
        os.rename(tmp, os.path.join(dest, name)); secs = max(1, time.time() - t0)
        log('copied %s as %s (%s in %s, %.1f MB/s)' % (orig, name, mb(n), dur(secs), n / secs / 1048576)); scan(quiet=True)
        return self.sj({'ok': True, 'name': name})

    def manifest(self, seg):   # "", "j", token, "<id>.json"
        p = self.find(seg[3].replace('.json', '')) if len(seg) >= 4 and seg[2] == TOKEN else None
        if not p or not os.path.isfile(p['path']): return self.send(404, 'text/plain', b'no such file')
        with open(p['path'], 'rb') as f: h = f.read(0x1000)
        psize = struct.unpack('>Q', h[0x430:0x438])[0]; dg = h[0xFE0:0x1000].hex(); size = os.path.getsize(p['path'])
        host = self.headers.get('Host') or '%s:%d' % (best_ip(), PORT)
        js = '{"originalFileSize":%d,"packageDigest":"%s","numberOfSplitFiles":1,"pieces":[{"url":"http://%s/f/%s/%s/x.pkg","fileOffset":0,"fileSize":%d,"hashValue":"0000000000000000000000000000000000000000"}]}' % (
            psize or size, dg, host, TOKEN, p['id'], size)
        log('manifest for %s (%d MB) sent' % (p['name'], size >> 20))
        self.send(200, 'application/json', js.encode())

    def file(self, seg):   # "", "f", token, id, name
        global active, last_dl, served
        p = self.find(seg[3]) if len(seg) >= 4 and seg[2] == TOKEN else None
        if not p or not os.path.isfile(p['path']): return self.send(404, 'text/plain', b'no such file')
        size = os.path.getsize(p['path']); a, b, part = 0, size - 1, False
        rg = self.headers.get('Range') or ''
        if rg.startswith('bytes='):
            ab = rg[6:].split(',')[0].split('-')
            try:
                if ab[0]: a = int(ab[0]); b = min(int(ab[1]), size - 1) if len(ab) > 1 and ab[1] else b
                elif len(ab) > 1 and ab[1]: a = max(0, size - int(ab[1]))
            except ValueError: return self.send(416, 'text/plain', b'', {'Content-Range': 'bytes */%d' % size})
            if a > b or a >= size: return self.send(416, 'text/plain', b'', {'Content-Range': 'bytes */%d' % size})
            part = True
        n = b - a + 1
        self.send_response(206 if part else 200)
        self.send_header('Content-Type', 'application/octet-stream'); self.send_header('Content-Length', str(n)); self.send_header('Accept-Ranges', 'bytes')
        if part: self.send_header('Content-Range', 'bytes %d-%d/%d' % (a, b, size))
        self.send_header('Connection', 'close'); self.end_headers(); self.close_connection = True
        if self.command == 'HEAD': return
        who = self.client_address[0]; key = (who, p['id']); fresh = False
        with L:
            active += 1; last_dl = time.time()
            x = xf.get(key)
            if not x or x.fin: x = xf[key] = Xfer(who, room_label(who), p['name'], size); fresh = True
            x.conns += 1
        if fresh: log('%s started %s (%s)%s' % (x.room, p['name'], mb(size), ' - from %s' % mb(a) if a else ''))
        pos = a; t0r = time.time(); how = 'complete'
        try:
            with open(p['path'], 'rb', buffering=0) as f:
                f.seek(a); left = n
                while left > 0:
                    buf = f.read(min(1 << 20, left))
                    if not buf: break
                    self.wfile.write(buf); left -= len(buf)
                    done = False
                    with L:
                        served += x.add(pos, pos + len(buf)); x.last_byte = last_dl = time.time()
                        if not x.fin and x.done >= x.size: x.fin = done = True
                    pos += len(buf)
                    if done:
                        finished(x, True); secs = max(1, x.last_byte - x.start)
                        log('%s finished %s: %s in %s (%.1f MB/s average)' % (x.room, p['name'], mb(size), dur(secs), size / secs / 1048576))
        except (BrokenPipeError, ConnectionResetError, socket.timeout, OSError) as e:
            how = 'PS4 closed it (%s)' % type(e).__name__
        finally:
            with L: active -= 1; last_dl = time.time(); x.conns -= 1
            line = '%s %s %s %s range=%s -> bytes %d-%d sent %d of %d in %.1f s, %s, UA=%s' % (time.strftime('%H:%M:%S'), room_label(who), self.command, p['name'][:40], rg or '-', a, b, pos - a, n, time.time() - t0r, how, (self.headers.get('User-Agent') or '-')[:40])
            with L: trace.append(line); del trace[:-400]
            try:
                with open(os.path.join(HERE, 'pkg-trace.log'), 'a', encoding='utf-8') as tf: tf.write(line + '\n')
            except OSError: pass


def push_now():
    global _last_pushed
    _last_pushed = ''


def main():
    global TOKEN
    TOKEN = token(); load_rooms(); load_folders()
    print('Round2 PKG server (Mac) %s - keep this window open. Page: http://localhost:%d/' % (VERSION, PORT), flush=True)
    for f in folders:
        if not os.path.isdir(f): log('folder not connected: %s (open smb://192.168.0.1 in Finder, then press Scan again)' % f)
    scan()
    srv = ThreadingHTTPServer(('0.0.0.0', PORT), H); srv.daemon_threads = True
    log('sharing on port %d - address %s' % (PORT, best_ip() or '?'))
    for t in (pusher, ticker, keep_awake, rescanner): threading.Thread(target=t, daemon=True).start()
    if '--no-page' not in sys.argv:
        try: subprocess.Popen(['open', 'http://localhost:%d/' % PORT])
        except OSError: pass
    try: srv.serve_forever()
    except KeyboardInterrupt: log('stopped')


if __name__ == '__main__':
    main()
