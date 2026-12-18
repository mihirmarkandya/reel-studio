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
