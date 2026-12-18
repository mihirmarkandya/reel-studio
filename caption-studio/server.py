#!/usr/bin/env python3
"""Caption Studio helper: serves the editor and runs ffmpeg for exports. Local only (127.0.0.1)."""
import math
import json, os, re, shutil, subprocess, sys, threading, time, uuid, webbrowser
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

ROOT = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(ROOT, 'work')
EXPORTS = os.path.join(ROOT, 'exports')         # DaVinci overlays
# finished videos: ~/Movies/Caption Studio by default; set CAPTION_STUDIO_OUT to send them somewhere else
REELS = os.path.expanduser(os.environ.get('CAPTION_STUDIO_OUT', '~/Movies/Caption Studio'))
PROJECTS = os.path.join(ROOT, 'projects')
KITS = os.path.join(ROOT, 'kits.json')          # the font/colour/spacing/look kits
USER_FONTS = os.path.join(ROOT, 'fonts', 'user')  # fonts added with “+ font”
FONT_EXT = ('.ttf', '.otf', '.woff', '.woff2')
BACKUPS = os.path.join(PROJECTS, 'backups')
PROJ_LOCK = threading.Lock()
LAST_BACKUP = {}


def project_file(video_name):
    """The project file for a video: an existing one in projects/ whose "name" is this video
    (so it can be renamed to anything, e.g. rakkar.captions.json), else <video>.captions.json."""
    os.makedirs(PROJECTS, exist_ok=True)
    for f in sorted(os.listdir(PROJECTS)):
        if f.endswith('.captions.json'):
            try:
                with open(os.path.join(PROJECTS, f)) as fh:
                    if json.load(fh).get('name') == video_name:
                        return os.path.join(PROJECTS, f)
            except Exception:
                pass
    base = re.sub(r'[^A-Za-z0-9_.-]+', '_', os.path.splitext(video_name)[0])[:80] or 'project'
    return os.path.join(PROJECTS, base + '.captions.json')


def save_project(video_name, data):
    with PROJ_LOCK:
        path = project_file(video_name)
        # keep a dated copy of the previous version at most every 10 minutes (last 30 kept)
        if os.path.exists(path) and time.time() - LAST_BACKUP.get(path, 0) > 600:
            os.makedirs(BACKUPS, exist_ok=True)
            stem = os.path.basename(path)[:-len('.captions.json')]
            shutil.copy2(path, os.path.join(BACKUPS, f"{stem}.{time.strftime('%Y-%m-%d_%H%M%S')}.captions.json"))
            LAST_BACKUP[path] = time.time()
            olds = sorted(f for f in os.listdir(BACKUPS) if f.startswith(stem + '.'))
            for f in olds[:-30]:
                os.remove(os.path.join(BACKUPS, f))
        tmp = path + '.tmp'
        with open(tmp, 'w') as fh:
            json.dump(data, fh, indent=1, ensure_ascii=False)
        os.replace(tmp, path)
        return path
def find(name):
    for p in [shutil.which(name), f'/opt/homebrew/bin/{name}', f'/usr/local/bin/{name}', os.path.join(ROOT, 'bin', name),
              os.path.join(ROOT, 'bin', name)]:
        if p and os.path.exists(p):
            return p
    return None


FFMPEG = find('ffmpeg')
FFPROBE = find('ffprobe')
VIDEOS, JOBS = {}, {}
SAFE = re.compile(r'^[A-Za-z0-9_.-]+$')
shutil.rmtree(WORK, ignore_errors=True)  # temp copies of videos from the last session
os.makedirs(WORK, exist_ok=True)
os.makedirs(EXPORTS, exist_ok=True)


def probe_ffmpeg(path):
    """Fallback when only ffmpeg (no ffprobe) is installed: parse `ffmpeg -i` output."""
    txt = subprocess.run([FFMPEG, '-hide_banner', '-i', path], capture_output=True, text=True,
                         stdin=subprocess.DEVNULL).stderr
    vline = next(l for l in txt.splitlines() if re.search(r'Stream #\S+.*: Video:', l))
    w, h = map(int, re.search(r', (\d{2,5})x(\d{2,5})', vline).groups())
    m = re.search(r'rotation of (-?[\d.]+) degrees', txt)
    if m and abs(round(float(m.group(1)))) % 180 == 90:
        w, h = h, w
    m = re.search(r'([\d.]+) fps', vline) or re.search(r'([\d.]+) tbr', vline)
    fps = float(m.group(1)) if m else 30.0
    fps_str = {29.97: '30000/1001', 59.94: '60000/1001', 23.98: '24000/1001', 23.976: '24000/1001'}.get(fps, f'{fps:g}')
    if fps_str.endswith('1001'):
        fps = float(fps_str.split('/')[0]) / 1001
    m = re.search(r'Duration: (\d+):(\d+):([\d.]+)', txt)
    dur = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0
    m = re.search(r'\((?:tv|pc)?,?\s*([\w-]+)/([\w-]+)/([\w-]+)', vline)
    space, prim, trc = m.groups() if m else (None, None, None)
    m = re.search(r'(\d+) kb/s', vline)
    return {'w': w, 'h': h, 'fps': fps, 'fpsStr': fps_str, 'duration': dur,
            'hdr': trc in ('arib-std-b67', 'smpte2084'),
            'color': {'color_primaries': prim, 'color_transfer': trc, 'color_space': space},
            'audio': bool(re.search(r'Stream #\S+.*: Audio:', txt)),
            'bitrate': int(m.group(1)) * 1000 if m else 0}


def probe(path):
    if not FFPROBE:
        return probe_ffmpeg(path)
    out = subprocess.run([FFPROBE, '-v', 'error', '-print_format', 'json', '-show_streams', '-show_format', path],
                         capture_output=True, text=True, check=True).stdout
    j = json.loads(out)
    v = next(s for s in j['streams'] if s['codec_type'] == 'video')
    w, h = int(v['width']), int(v['height'])
    rot = 0
    for sd in v.get('side_data_list', []) or []:
        if 'rotation' in sd:
            rot = int(float(sd['rotation']))
    rot = rot or int(v.get('tags', {}).get('rotate', 0) or 0)
    if abs(rot) % 180 == 90:
        w, h = h, w

    def frac(s):
        try:
            a, b = s.split('/')
            return float(a) / float(b) if float(b) else 0
        except Exception:
            return 0
    fps_str = v.get('r_frame_rate', '30/1')
    if not 1 <= frac(fps_str) <= 120:
        fps_str = v.get('avg_frame_rate', '30/1')
    if not 1 <= frac(fps_str) <= 120:
        fps_str = '30/1'
    dur = float(j['format'].get('duration') or v.get('duration') or 0)
    return {
        'w': w, 'h': h, 'fps': frac(fps_str), 'fpsStr': fps_str, 'duration': dur,
        'hdr': v.get('color_transfer') in ('arib-std-b67', 'smpte2084'),
        'color': {k: v.get(k) for k in ('color_primaries', 'color_transfer', 'color_space')},
        'audio': any(s['codec_type'] == 'audio' for s in j['streams']),
        'bitrate': int(v.get('bit_rate') or j['format'].get('bit_rate') or 0),
    }


def unique(path):
    base, ext = os.path.splitext(path)
    n, p = 2, path
    while os.path.exists(p):
        p, n = f'{base}-{n}{ext}', n + 1
    return p


def final_path(name):
    """Where a finished video goes: the output folder (REELS), or exports/ if its parent folder is not there. Never replaces a file."""
    folder = EXPORTS
    if os.path.isdir(os.path.dirname(REELS)):
        os.makedirs(REELS, exist_ok=True)
        folder = REELS
    return unique(os.path.join(folder, name))


def hlg_lut():
    """Colour table that turns on-screen colours into HLG HDR ones, so a caption exports in the colour that was picked.
    White stays the brightest white."""
    path = os.path.join(WORK, 'srgb_to_hlg_v1.cube')
    if os.path.exists(path):
        return path
    n = 33
    lin = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in (i / (n - 1) for i in range(n))]
    a, b, c = 0.17883277, 0.28466892, 0.55991073
    oetf = lambda e: math.sqrt(3 * e) if e <= 1 / 12 else a * math.log(12 * e - b) + c
    rows = [f'LUT_3D_SIZE {n}']
    for B in lin:
        for G in lin:
            for R in lin:
                x = (0.6274 * R + 0.3293 * G + 0.0433 * B, 0.0691 * R + 0.9195 * G + 0.0114 * B, 0.0164 * R + 0.0880 * G + 0.8956 * B)
                y = 0.2627 * x[0] + 0.6780 * x[1] + 0.0593 * x[2]
                k = y ** (-1 / 6) if y > 0 else 0  # undo the display's HDR curve
                rows.append(' '.join(f'{min(1, max(0, oetf(v * k))):.6f}' for v in x))
    os.makedirs(WORK, exist_ok=True)
    tmp = path + f'.{threading.get_ident()}.tmp'
    with open(tmp, 'w') as f:
        f.write('\n'.join(rows) + '\n')
    os.replace(tmp, path)
    return path


def caption_color(V):
    """Filters that put the caption frames in the footage's own colour space."""
    col = V['color']
    m = {'bt2020nc': 'bt2020', 'bt709': 'bt709'}.get(col.get('color_space'))
    yuv = f',scale=out_color_matrix={m}:out_range=tv,format=yuva444p10le' if m else ''
    if col.get('color_transfer') != 'arib-std-b67':
        return yuv
    return f",format=rgba64le,lut3d=file='{hlg_lut()}':interp=tetrahedral" + yuv


def render(job, vid, mode, entries):
    J = JOBS[job]
    try:
        V = VIDEOS[vid]
        jdir = os.path.join(WORK, job)
        fps = V['fps']
        missing = [n for n, _ in entries if not os.path.exists(os.path.join(jdir, 'frames', n))]
        if missing:
            raise RuntimeError(f'{len(missing)} caption frames did not arrive (e.g. {missing[0]}). Try exporting again.')
        lst = os.path.join(jdir, 'list.txt')
        with open(lst, 'w') as f:
            f.write('ffconcat version 1.0\n')
            for name, frames in entries:
                f.write(f"file 'frames/{name}'\nduration {frames / fps:.6f}\n")
            f.write(f"file 'frames/{entries[-1][0]}'\n")
        total = sum(fr for _, fr in entries) / fps
        stem = os.path.splitext(os.path.basename(V['path']))[0]
        common = [FFMPEG, '-y', '-hide_banner', '-nostats', '-progress', 'pipe:1']
        if mode == 'overlay':
            out = unique(os.path.join(EXPORTS, f'{stem}_captions_overlay.mov'))
            cmd = common + ['-f', 'concat', '-safe', '0', '-i', lst, '-t', f'{total:.3f}',
                            '-vf', f"fps={V['fpsStr']},format=yuva444p10le",
                            '-c:v', 'prores_ks', '-profile:v', '4444', '-pix_fmt', 'yuva444p10le', '-vendor', 'apl0', out]
        else:
            out = os.path.join(jdir, 'final.mp4')  # moved to the output folder once it is complete
            fc = (f"[0:v]setpts=PTS-STARTPTS[v];[1:v]fps={V['fpsStr']},format=rgba{caption_color(V)},setpts=PTS-STARTPTS[o];"
                  f"[v][o]overlay=0:0:eof_action=pass:format=auto[out]")
            cmd = common + ['-i', V['path'], '-f', 'concat', '-safe', '0', '-i', lst, '-filter_complex', fc,
                            '-map', '[out]', '-map', '0:a:0?']
            if V['hdr']:
                c = V['color']
                br = max(V['bitrate'], 12_000_000)
                cmd += ['-c:v', 'hevc_videotoolbox', '-b:v', str(br), '-pix_fmt', 'p010le', '-tag:v', 'hvc1',
                        '-color_primaries', c['color_primaries'] or 'bt2020',
                        '-color_trc', c['color_transfer'], '-colorspace', c['color_space'] or 'bt2020nc']
            else:
                cmd += ['-c:v', 'libx264', '-crf', '17', '-preset', 'medium', '-pix_fmt', 'yuv420p']
            cmd += ['-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', out]
        log = open(os.path.join(jdir, 'ffmpeg.log'), 'w')
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=log, text=True)
        for line in p.stdout:
            m = re.match(r'out_time_(?:us|ms)=(\d+)', line)
            if m and total > 0:
                J['progress'] = min(0.99, int(m.group(1)) / 1e6 / total)
        p.wait()
        log.close()
        if p.returncode != 0:
            tail = open(os.path.join(jdir, 'ffmpeg.log')).read()[-800:]
            raise RuntimeError('ffmpeg failed: ' + tail)
        if mode != 'overlay':
            done = final_path(f'{stem}_captions.mp4')
            shutil.move(out, done)
            out = done
        shutil.rmtree(jdir, ignore_errors=True)
        J.update(state='done', progress=1, output=out)
    except Exception as e:
        J.update(state='error', error=str(e))


VENV_PY = os.path.join(ROOT, '.venv', 'bin', 'python')
MODELS = {'best': 'mlx-community/whisper-large-v3-turbo', 'fast': 'mlx-community/whisper-small-mlx'}


def ensure_model(repo, J):
    """Download a Whisper model once into ./models with curl (Python's HF downloader stalls on this setup)."""
    mdir = os.path.join(ROOT, 'models', repo.split('/')[-1])
    if os.path.exists(os.path.join(mdir, 'config.json')) and any(
            f.startswith('weights.') for f in os.listdir(mdir)):
        return mdir
    os.makedirs(mdir, exist_ok=True)
    api = json.loads(subprocess.run(['curl', '-sfL', f'https://huggingface.co/api/models/{repo}?blobs=true'],
                                    capture_output=True, text=True, check=True).stdout)
    files = [(s['rfilename'], s.get('size') or 0) for s in api['siblings']
             if s['rfilename'] == 'config.json' or s['rfilename'].startswith('weights.')]
    files.sort(key=lambda f: f[0] != 'config.json')  # config last-to-finish marks a complete download
    files.reverse()
    total = sum(sz for _, sz in files) or 1
    done = 0
    for name, size in files:
        dst, tmp = os.path.join(mdir, name), os.path.join(mdir, name + '.part')
        p = subprocess.Popen(['curl', '-sfL', '-C', '-', '-o', tmp, f'https://huggingface.co/{repo}/resolve/main/{name}'])
        while p.poll() is None:
            got = os.path.getsize(tmp) if os.path.exists(tmp) else 0
            J.update(progress=(done + got) / total,
                     note=f'Downloading the speech model, one time only ({(done + got) / 1e9:.2f} of {total / 1e9:.1f} GB)…')
            time.sleep(0.5)
        if p.returncode != 0:
            raise RuntimeError('Could not download the speech model. Check the internet connection and try again.')
        os.replace(tmp, dst)
        done += size
    return mdir


def transcribe(job, vid, lang, model):
    J = JOBS[job]
    try:
        if not os.path.exists(VENV_PY):
            raise RuntimeError('Transcription is not installed yet (missing .venv). Run setup again.')
        V = VIDEOS[vid]
        jdir = os.path.join(WORK, job)
        wav, out = os.path.join(jdir, 'audio.wav'), os.path.join(jdir, 'words.json')
        J['note'] = 'Extracting audio…'
        subprocess.run([FFMPEG, '-y', '-loglevel', 'error', '-i', V['path'], '-map', '0:a:0', '-vn', '-ac', '1',
                        '-ar', '16000', wav], check=True, stdin=subprocess.DEVNULL, capture_output=True)
        repo = MODELS.get(model, MODELS['best'])
        mdir = ensure_model(repo, J)
        J.update(note='Listening…', progress=0)
        env = dict(os.environ, PATH=os.path.dirname(FFMPEG) + os.pathsep + os.environ.get('PATH', ''))  # Whisper calls `ffmpeg` by name
        p = subprocess.Popen([VENV_PY, os.path.join(ROOT, 'transcribe.py'), wav, out, lang, mdir], env=env,
                             stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True, bufsize=1)
        buf, errtail = '', ''
        while True:
            ch = p.stderr.read(256)
            if not ch:
                break
            buf = (buf + ch)[-400:]
            errtail = (errtail + ch)[-1500:]
            m = re.findall(r'(\d+)%\|', buf)
            if m:
                J['progress'] = int(m[-1]) / 100
                J['note'] = 'Listening…'
        p.wait()
        if p.returncode != 0:
            raise RuntimeError('Transcription failed: ' + errtail.strip()[-600:])
        J.update(state='done', progress=1, result=json.load(open(out)))
        shutil.rmtree(jdir, ignore_errors=True)
    except subprocess.CalledProcessError:
        J.update(state='error', error='This video has no audio track to transcribe.')
    except Exception as e:
        J.update(state='error', error=str(e))


def cutout(job, vid, r):
    """Cut out what a caption should pass behind (see cutout.py)."""
    J = JOBS[job]
    try:
        if not os.path.exists(VENV_PY):
            raise RuntimeError('The cutout tool is not installed (missing .venv).')
        V = VIDEOS[vid]
        fps, last = V['fps'], max(0, int(V['duration'] * V['fps']) - 1)
        f = lambda t: min(last, max(0, int(float(t) * fps + 0.02)))
        q = {'do': r['do'], 'ffmpeg': FFMPEG, 'path': V['path'], 'w': V['w'], 'h': V['h'], 'fps': fps, 'ref': f(r['t'])}
        mid = uuid.uuid4().hex[:12]
        if r['do'] != 'preview':
            q.update(first=max(0, f(r['start']) - 6), last=min(last, f(r['end']) + 6))  # a little spare for small timing changes
            if q['last'] - q['first'] > 900:
                raise RuntimeError('That caption is longer than 30 seconds. Split it first.')
        if r['do'] == 'frames':
            q.update(mode='people' if r.get('mode') == 'people' else 'object', off=[[float(x), float(y)] for x, y in r.get('off', [])],
                     out=os.path.join(PROJECTS, 'cutouts', mid))
        if r['do'] == 'track':
            q['pts'] = [[float(x), float(y)] for x, y in r['pts']]
        p = subprocess.Popen([VENV_PY, os.path.join(ROOT, 'cutout.py')], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, text=True)
        p.stdin.write(json.dumps(q))
        p.stdin.close()
        res = None
        for line in p.stdout:
            m = json.loads(line)
            if 'error' in m:
                raise RuntimeError(m['error'])
            if 'p' in m:
                J['progress'] = m['p']
            res = m.get('result', res)
        p.wait()
        if res is None:
            raise RuntimeError('The cutout stopped early. Try again.')
        if r['do'] != 'preview':
            res['fps'] = fps
        if r['do'] == 'frames':
            res['dir'] = 'projects/cutouts/' + mid
        J.update(state='done', progress=1, result=res)
    except Exception as e:
        J.update(state='error', error=str(e))


class H(SimpleHTTPRequestHandler):
    def end_headers(self):
        if urlparse(self.path).path in ('/', '/index.html'):
            self.send_header('Cache-Control', 'no-cache')  # always open the newest version of the tool
        super().end_headers()

    def __init__(self, *a, **k):
        super().__init__(*a, directory=ROOT, **k)

    def log_message(self, *a):
        pass

    def send_json(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def body_to(self, path):
        n = int(self.headers.get('Content-Length', 0))
        with open(path, 'wb') as f:
            while n > 0:
                chunk = self.rfile.read(min(n, 1 << 20))
                if not chunk:
                    break
                f.write(chunk)
                n -= len(chunk)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == '/api/status':
            job = parse_qs(u.query).get('job', [''])[0]
            return self.send_json(JOBS.get(job) or {'state': 'error', 'error': 'unknown job'})
        if u.path == '/api/kits':
            kits = None
            if os.path.exists(KITS):
                with open(KITS) as fh:
                    kits = json.load(fh)
            fonts = sorted(f for f in os.listdir(USER_FONTS) if f.lower().endswith(FONT_EXT)) if os.path.isdir(USER_FONTS) else []
            return self.send_json({'kits': kits, 'fonts': fonts})
        if u.path == '/api/project':
            name = parse_qs(u.query).get('name', [''])[0]
            path = project_file(name)
            if not name or not os.path.exists(path):
                return self.send_json({'file': os.path.relpath(path, ROOT) if name else None})
            with open(path) as fh:
                return self.send_json({'file': os.path.relpath(path, ROOT), 'project': json.load(fh)})
        if u.path.startswith('/work/') or u.path.endswith('.py'):
            return self.send_error(404)
        return super().do_GET()

    def do_POST(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if u.path == '/api/video':
                name = re.sub(r'[^A-Za-z0-9_.-]+', '_', q.get('name', 'video.mp4'))[-80:] or 'video.mp4'
                vid = uuid.uuid4().hex[:12]
                d = os.path.join(WORK, 'v_' + vid)
                os.makedirs(d)
                path = os.path.join(d, name)
                self.body_to(path)
                info = probe(path)
                VIDEOS[vid] = dict(info, path=path)
                return self.send_json(dict(info, vid=vid))
            if u.path == '/api/job':
                job = uuid.uuid4().hex[:12]
                os.makedirs(os.path.join(WORK, job, 'frames'))
                JOBS[job] = {'state': 'uploading', 'progress': 0}
                return self.send_json({'job': job})
            if u.path == '/api/frame':
                job, name = q.get('job', ''), q.get('name', '')
                if job not in JOBS or not SAFE.match(name) or not name.endswith('.png'):
                    return self.send_json({'error': 'bad frame'}, 400)
                self.body_to(os.path.join(WORK, job, 'frames', name))
                return self.send_json({'ok': True})
            if u.path == '/api/render':
                n = int(self.headers.get('Content-Length', 0))
                r = json.loads(self.rfile.read(n))
                job, vid = r['job'], r['vid']
                if job not in JOBS or vid not in VIDEOS:
                    return self.send_json({'error': 'Video not found: reopen it in the editor.'}, 400)
                entries = [(str(a), int(b)) for a, b in r['entries'] if SAFE.match(str(a))]
                JOBS[job] = {'state': 'rendering', 'progress': 0}
                threading.Thread(target=render, args=(job, vid, r.get('mode', 'burn'), entries), daemon=True).start()
                return self.send_json({'ok': True})
            if u.path == '/api/transcribe':
                n = int(self.headers.get('Content-Length', 0))
                r = json.loads(self.rfile.read(n))
                if r.get('vid') not in VIDEOS:
                    return self.send_json({'error': 'Video not found: reopen it in the editor.'}, 400)
                lang = r.get('lang', 'auto')
                if not re.match(r'^[a-z]{2,8}$', lang):
                    lang = 'auto'
                job = uuid.uuid4().hex[:12]
                os.makedirs(os.path.join(WORK, job))
                JOBS[job] = {'state': 'running', 'progress': 0, 'note': 'Starting…'}
                threading.Thread(target=transcribe, args=(job, r['vid'], lang, r.get('model', 'best')), daemon=True).start()
                return self.send_json({'job': job})
            if u.path == '/api/cutout':
                r = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))))
                if r.get('vid') not in VIDEOS:
                    return self.send_json({'error': 'Video not found: reopen it in the editor.'}, 400)
                if r.get('do') not in ('preview', 'frames', 'track'):
                    return self.send_json({'error': 'bad request'}, 400)
                job = uuid.uuid4().hex[:12]
                JOBS[job] = {'state': 'running', 'progress': 0}
                threading.Thread(target=cutout, args=(job, r['vid'], r), daemon=True).start()
                return self.send_json({'job': job})
            if u.path == '/api/kits':
                data = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))))
                if not isinstance(data, list) or not data or not all(isinstance(k, dict) and k.get('id') and isinstance(k.get('fonts'), list) for k in data):
                    return self.send_json({'error': 'bad kits'}, 400)
                with PROJ_LOCK:
                    with open(KITS + '.tmp', 'w') as fh:
                        json.dump(data, fh, indent=1, ensure_ascii=False)
                    os.replace(KITS + '.tmp', KITS)
                return self.send_json({'ok': True})
            if u.path == '/api/font':
                stem, ext = os.path.splitext(os.path.basename(q.get('name', '')))
                stem = re.sub(r'[^A-Za-z0-9 _-]+', '', stem).strip()[:60]
                if not stem or ext.lower() not in FONT_EXT:
                    return self.send_json({'error': 'That is not a font file (.ttf, .otf, .woff, .woff2).'}, 400)
                os.makedirs(USER_FONTS, exist_ok=True)
                self.body_to(os.path.join(USER_FONTS, stem + ext.lower()))
                return self.send_json({'name': stem, 'file': stem + ext.lower()})
            if u.path == '/api/project':
                n = int(self.headers.get('Content-Length', 0))
                data = json.loads(self.rfile.read(n))
                name = q.get('name', '')
                if not name or data.get('name') != name or not isinstance(data.get('captions'), list):
                    return self.send_json({'error': 'bad project'}, 400)
                return self.send_json({'file': os.path.relpath(save_project(name, data), ROOT)})
            if u.path == '/api/reveal':
                n = int(self.headers.get('Content-Length', 0))
                p = os.path.realpath(os.path.join(ROOT, json.loads(self.rfile.read(n)).get('path', '')))
                if p.startswith((EXPORTS + os.sep, PROJECTS + os.sep, os.path.realpath(REELS) + os.sep)) and os.path.exists(p):
                    subprocess.run(['open', '-R', p])
                return self.send_json({'ok': True})
        except Exception as e:
            return self.send_json({'error': str(e)}, 500)
        self.send_error(404)


if __name__ == '__main__':
    if not FFMPEG:
        sys.exit('ffmpeg not found. Install it with:  brew install ffmpeg')
    port = int(os.environ.get('CAPTION_STUDIO_PORT', '8790'))
    while True:
        try:
            srv = ThreadingHTTPServer(('127.0.0.1', port), H)
            break
        except OSError:
            port += 1
    url = f'http://localhost:{port}/'
    print(f'Caption Studio running at {url}  (finished videos go to {REELS})\nClose this window to stop it.')
    if '--no-open' not in sys.argv:
        webbrowser.open(url)
    srv.serve_forever()
