"""Voice: bring in a recorded voiceover, or make one in your own voice (clone), then find when each script line is said."""
import difflib, json, os, re, subprocess, tempfile
from core import CAPTION_STUDIO, Reel, die, ff, probe, say, settings


def import_cmd(reel, path):
    if not os.path.exists(path):
        die(f'Not found: {path}')
    os.makedirs(reel.path('voice'), exist_ok=True)
    out = reel.path('voice', 'voice.wav')
    ff(['-i', path, '-vn', '-ac', '1', '-ar', '48000', out])   # the original recording is only read
    reel.p['voice'] = {'how': 'recorded', 'from': os.path.basename(path), 'file': 'voice/voice.wav'}
    finish(reel)


def clone_cmd(reel):
    """Same recipe as VoiceClone/make_vo.sh: F5-TTS on this Mac, ~3.1 words a second, 0.75 s between lines, loudness -16 LUFS."""
    s = settings()
    py, ref, ref_text = s['voice_python'], s['voice_sample'], s['voice_sample_text']
    if not (py and os.path.exists(py) and ref and os.path.exists(ref) and ref_text):
        die('Voice cloning is not set up: add voice_python, voice_sample and voice_sample_text to '
            '~/Library/Application Support/Reel Studio/settings.json')
    ref_len = probe(ref)['duration']
    tmp = tempfile.mkdtemp()
    parts = []
    for i, line in enumerate(reel.p['lines']):
        if silent(line):
            continue
        n = len(line.split())
        say(f'  Line {i + 1} ({n} words)…')
        raw, p = f'{tmp}/raw_{i}.wav', f'{tmp}/p_{i}.wav'
        r = subprocess.run([py, '-m', 'f5_tts_mlx.generate', '--ref-audio', ref, '--ref-text', ref_text, '--text', line,
                            '--output', raw, '--seed', '7', '--duration', str(round(ref_len + n / 3.1 + 0.3, 2))],
                           capture_output=True, text=True)
        if r.returncode or not os.path.exists(raw):
            die('Voice clone failed: ' + r.stderr[-600:])
        ff(['-i', raw, '-af', 'silenceremove=start_periods=1:start_threshold=-40dB,areverse,'
            'silenceremove=start_periods=1:start_threshold=-40dB,areverse,apad=pad_dur=0.75', '-ar', '48000', '-ac', '1', p])
        parts.append(p)
    os.makedirs(reel.path('voice'), exist_ok=True)
    ins = sum([['-i', p] for p in parts], [])
    ff(ins + ['-filter_complex', ''.join(f'[{i}]' for i in range(len(parts))) +
              f'concat=n={len(parts)}:v=0:a=1,loudnorm=I=-16:TP=-1.5:LRA=11', '-ar', '48000', reel.path('voice', 'voice.wav')])
    reel.p['voice'] = {'how': 'clone', 'file': 'voice/voice.wav'}
    finish(reel)


# ---------- when is each line said?
def words_of(text):
    return [re.sub(r"[^a-z0-9']", '', w.lower()) for w in text.split()]


def transcribe(wav):
    """Word times from Whisper, using Caption Studio's own on-device setup (transcribe.py, unchanged)."""
    py = os.path.join(CAPTION_STUDIO, '.venv', 'bin', 'python')
    model = os.path.join(CAPTION_STUDIO, 'models', 'whisper-large-v3-turbo')
    if not os.path.exists(py):
        die('The speech tool is not installed yet (caption-studio/.venv).')
    if not os.path.exists(os.path.join(model, 'config.json')):
        say('Downloading the speech model, one time only (about 1.6 GB)…')
        r = subprocess.run([py, '-c', 'import sys; sys.path.insert(0, sys.argv[1]); import server; '
                            "server.ensure_model('mlx-community/whisper-large-v3-turbo', {})", CAPTION_STUDIO],
                           capture_output=True, text=True)  # Caption Studio's own downloader, unchanged
        if r.returncode or not os.path.exists(os.path.join(model, 'config.json')):
            die('Could not download the speech model. Check the internet connection and try again.')
    tmp = tempfile.mkdtemp()
    w16, out = f'{tmp}/a.wav', f'{tmp}/w.json'
    ff(['-i', wav, '-ac', '1', '-ar', '16000', w16])
    from core import find_ffmpeg
    env = dict(os.environ, PATH=os.path.dirname(find_ffmpeg()) + os.pathsep + os.environ.get('PATH', ''))
    r = subprocess.run([py, os.path.join(CAPTION_STUDIO, 'transcribe.py'), w16, out, 'en', model],
                       capture_output=True, text=True, env=env)
    if r.returncode:
        die('Listening to the voice failed: ' + r.stderr[-600:])
    return json.load(open(out))


def silent(line):
    """A line in [brackets] is picture only (nothing is said), e.g. [end shot]."""
    return line.startswith('[') and line.endswith(']')


def timing(lines, heard, total):
    """Line start times: match the script's words to the heard words, take each line's first matched word."""
    script = [(i, w) for i, line in enumerate(lines) if not silent(line) for w in words_of(line) if w]
    hw = [words_of(w['w'])[0] if words_of(w['w']) else '' for w in heard]
    sm = difflib.SequenceMatcher(None, [w for _, w in script], hw, autojunk=False)
    first, last = {}, {}
    for a, b, n in sm.get_matching_blocks():
        for k in range(n):
            li = script[a + k][0]
            first.setdefault(li, heard[b + k]['s'])
            last[li] = heard[b + k]['e']
    if lines and silent(lines[-1]):
        total += 2.0                     # a closing picture-only shot gets two seconds after the voice
    for i, line in enumerate(lines):     # a picture-only line starts just after the line before it ends
        if silent(line) and i and (i - 1) in last:
            first[i] = last[i - 1] + 0.25
    starts, prev = [], 0.0
    for i in range(len(lines)):          # a line nobody heard starts halfway between its neighbours
        if i in first and first[i] >= prev:
            prev = first[i]
        else:
            nxt = next((first[j] for j in range(i + 1, len(lines)) if j in first), total)
            prev = prev + (nxt - prev) / 2 if i else 0.0
        starts.append(round(prev, 3))
    starts[0] = 0.0
    out = []
    for i, s in enumerate(starts):
        out.append({'line': i, 'start': s, 'end': starts[i + 1] if i + 1 < len(starts) else total})
    return out, sum(1 for i in range(len(lines)) if i in first)


def finish(reel):
    wav = reel.path(reel.p['voice']['file'])
    total = probe(wav)['duration']
    say('Listening to the voice to time each line…')
    heard = transcribe(wav)
    t, found = timing(reel.p["lines"], heard["words"], round(total + 0.6, 3))   # a breath of picture after the last word
    reel.p['timing'] = t
    reel.p['voice']['seconds'] = round(total, 2)
    json.dump(heard, open(reel.path('voice', 'words.json'), 'w'), ensure_ascii=False, indent=0)
    reel.done('voice')
    say(f'Voice is {total:.1f}s; found {found} of {len(t)} lines in it.')
    for x in t:
        say(f"  {x['line'] + 1:>2}. {x['start']:6.2f}s  {reel.p['lines'][x['line']][:60]}")
