"""Shared pieces for every Reel Studio step: settings, the reel's project.json, ffmpeg, Finder labels."""
import json, os, plistlib, re, shutil, subprocess, sys, time

ENGINE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(ENGINE)
# the installed app passes its own copies; working from the repo they are next to the engine
CAPTION_STUDIO = os.environ.get('REEL_CAPTION_STUDIO') or os.path.join(REPO, 'caption-studio')
APP_SUPPORT = os.path.expanduser('~/Library/Application Support/Reel Studio')
SETTINGS = os.environ.get('REEL_STUDIO_SETTINGS') or os.path.join(APP_SUPPORT, 'settings.json')  # override for tests

# The order of the steps; each one marks itself done in project.json
STEPS = ['script', 'shots', 'voice', 'roughcut', 'stabilise', 'colour', 'captions', 'music', 'export']
LABEL = {'script': 'Script', 'shots': 'Shots', 'voice': 'Voice', 'roughcut': 'Rough cut', 'stabilise': 'Stabilised',
         'colour': 'Colour', 'captions': 'Captions', 'music': 'Music', 'export': 'Exported'}
_CUT = ['roughcut', 'stabilise', 'colour', 'captions', 'export']
STALE = {'script': ['shots', 'voice'] + _CUT, 'shots': _CUT, 'voice': _CUT, 'roughcut': _CUT[1:],
         'stabilise': _CUT[2:], 'colour': _CUT[3:], 'captions': ['export'], 'music': ['export'], 'export': []}
W, H, FPS = 1080, 1920, 30


def say(msg):
    print(msg, flush=True)


def die(msg):
    sys.exit('✗ ' + msg)


# ---------- settings (personal: lives on this Mac, never in the repo)
def _default_settings():
    mmak = os.path.expanduser('~/Downloads/MMAK')
    home = mmak if os.path.isdir(mmak) else os.path.expanduser('~/Movies')
    return {
        'reels_folder': os.path.join(home, 'Reel Studio'),
        'finished_folder': os.path.join(mmak, 'Reels') if os.path.isdir(mmak) else os.path.expanduser('~/Movies/Reel Studio/Finished'),
        'shot_log': os.path.join(mmak, 'Raw_Footage', 'Shot_Log.csv') if os.path.isdir(mmak) else '',
        'voice_python': '',      # a Python that has f5-tts-mlx installed (voice cloning)
        'voice_sample': '',      # ~10 s of the person's own voice, no music
        'voice_sample_text': '', # exactly what is said in that sample
        'caption_port': 8792,
    }


def settings():
    s = _default_settings()
    if os.path.exists(SETTINGS):
        s.update(json.load(open(SETTINGS)))
    else:
        os.makedirs(APP_SUPPORT, exist_ok=True)
        json.dump(s, open(SETTINGS, 'w'), indent=1)
    return s


# ---------- tools
def find_ffmpeg():
    for p in [os.environ.get('REEL_FFMPEG'), os.path.join(REPO, 'bin', 'ffmpeg'), shutil.which('ffmpeg'), '/opt/homebrew/bin/ffmpeg', '/usr/local/bin/ffmpeg',
              os.path.expanduser('~/Downloads/MMAK/_browser/bin/ffmpeg')]:
        if p and os.path.exists(p):
            return p
    die('ffmpeg not found.')


FF = None


def ff(args, quiet=True):
    global FF
    FF = FF or find_ffmpeg()
    r = subprocess.run([FF, '-hide_banner', '-y'] + (['-loglevel', 'error'] if quiet else []) + args,
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if r.returncode:
        die('ffmpeg failed: ' + r.stderr[-1200:])
    return r


def probe(path):
    """Size, length, rotation and HDR of a video, read from ffmpeg's own report (no ffprobe needed)."""
    global FF
    FF = FF or find_ffmpeg()
    t = subprocess.run([FF, '-hide_banner', '-i', path], capture_output=True, text=True, stdin=subprocess.DEVNULL).stderr
    d = re.search(r'Duration: (\d+):(\d+):([\d.]+)', t)
    v = re.search(r'Stream #\S+: Video: ([^\n]+)', t)
    sz = re.search(r', (\d{2,5})x(\d{2,5})', v.group(1)) if v else None
    rot = re.search(r'rotation of (-?[\d.]+)', t) or re.search(r'rotate\s*:\s*(-?\d+)', t)
    return {
        'duration': int(d.group(1)) * 3600 + int(d.group(2)) * 60 + float(d.group(3)) if d else 0,
        'w': int(sz.group(1)) if sz else 0, 'h': int(sz.group(2)) if sz else 0,
        'rotation': abs(round(float(rot.group(1)))) % 180 if rot else 0,
        'hdr': bool(v and re.search(r'arib-std-b67|smpte2084', v.group(1))),
        'audio': 'Audio:' in t,
    }


# ---------- the reel's project
class Reel:
    def __init__(self, folder):
        self.dir = os.path.abspath(folder)
        self.file = os.path.join(self.dir, 'project.json')
        if not os.path.exists(self.file):
            die(f'No project.json in {self.dir}')
        self.p = json.load(open(self.file))

    @property
    def name(self):
        return self.p['name']

    def path(self, *parts):
        return os.path.join(self.dir, *parts)

    def save(self):
        self.p['updated'] = time.strftime('%Y-%m-%d %H:%M')
        tmp = self.file + '.tmp'
        json.dump(self.p, open(tmp, 'w'), indent=1, ensure_ascii=False)
        os.replace(tmp, self.file)

    def done(self, step, **outputs):
        self.p['steps'][step] = time.strftime('%Y-%m-%d %H:%M')
        # a step redone makes the steps built on it stale (music is your choice, so it stays)
        for later in STALE[step]:
            self.p['steps'][later] = None
        self.p.setdefault('outputs', {}).update(outputs)
        self.save()
        finder_tag(self.dir, '✓ ' + LABEL[step])

    def is_done(self, step):
        return bool(self.p['steps'].get(step))

    def need(self, *steps):
        for s in steps:
            if not self.is_done(s):
                die(f'Do the {LABEL[s]} step first.')


def finder_tag(path, tag):
    """One Finder label on the reel folder showing the last step done, e.g. '✓ Rough cut'."""
    data = plistlib.dumps([tag], fmt=plistlib.FMT_BINARY).hex()
    subprocess.run(['xattr', '-wx', 'com.apple.metadata:_kMDItemUserTags', data, path], capture_output=True)


def slug(name):
    return re.sub(r'[^A-Za-z0-9 _-]+', '', name).strip() or 'Reel'


def unique(path):
    base, ext = os.path.splitext(path)
    n, out = 2, path
    while os.path.exists(out):
        out = f'{base}-{n}{ext}'
        n += 1
    return out


# ---------- whose reel is it
OWNERS = ('Mihir', 'Aparika')


def owner_ok(owner, people):
    """A Mihir reel never shows Aparika, and the other way round. Strangers, hands, places and empty "people" are fine."""
    p = (people or '').lower()
    if owner not in OWNERS:
        return True
    other = [o for o in OWNERS if o != owner][0].lower()
    return other not in p and 'both' not in p


# ---------- turning a pasted script into shots
_ABBR = {'mr.', 'mrs.', 'ms.', 'dr.', 'st.', 'vs.', 'etc.', 'e.g.', 'i.e.'}
_JOIN = {'and', 'but', 'because', 'then', 'while', 'so', 'when', 'which', 'as', 'until', 'where', 'though'}
MAX_WORDS, MIN_WORDS = 13, 4


def _sentences(text):
    words, out, cur = text.split(), [], []
    for i, w in enumerate(words):
        cur.append(w)
        if re.search(r'[.!?…]["”’\')\]]*$', w) and w.lower() not in _ABBR:
            nxt = words[i + 1] if i + 1 < len(words) else ''
            if not nxt or re.match(r'["“‘\'(\[]?[A-Z0-9]', nxt):
                out.append(cur); cur = []
    if cur:
        out.append(cur)
    return out


def _split_long(ws):
    """Cut a long run of words at its most natural spot (comma, then a joining word), nearest the middle, until each part is short."""
    if len(ws) <= MAX_WORDS:
        return [ws]
    ok = range(MIN_WORDS - 1, len(ws) - MIN_WORDS + 1)
    after_comma = [i for i in ok if re.search(r'[,;:—–-]["”’]?$', ws[i])]
    before_join = [i - 1 for i in ok if i < len(ws) and ws[i].lower().strip(',') in _JOIN]
    cands = after_comma or before_join
    if not cands:
        return [ws] if len(ws) <= MAX_WORDS + 4 else _split_long_at(ws, len(ws) // 2 - 1)
    k = min(cands, key=lambda i: abs((i + 1) - len(ws) / 2))
    return _split_long(ws[:k + 1]) + _split_long(ws[k + 1:])


def _split_long_at(ws, k):
    return _split_long(ws[:k + 1]) + _split_long(ws[k + 1:])


def split_lines(text):
    """One line per shot. Lines that are already short stay as they are; a pasted paragraph is cut into sentences and
    phrases of about 5 to 13 words. A line in [brackets] is a picture-only shot and is never changed."""
    raw = [l.strip() for l in text.splitlines() if l.strip() and not l.strip().startswith('#')]
    lines = []
    for l in raw:
        if l.startswith('[') and l.endswith(']'):
            lines.append(l); continue
        for s in _sentences(l):
            lines.extend(' '.join(p) for p in _split_long(s))
    merged = []   # a tiny fragment ("Pani hamesha kam.") joins its neighbour instead of being a one-second shot
    for l in lines:
        n = len(l.split())
        if merged and not l.startswith('[') and not merged[-1].startswith('[') and n < MIN_WORDS \
                and len(merged[-1].split()) + n <= MAX_WORDS + 3:
            merged[-1] += ' ' + l
        else:
            merged.append(l)
    return merged
