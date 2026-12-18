"""Shot selection: one shot per script line.
Three ways in:
  picks  - your own choice: the Footage Browser's "Copy for Claude" text, or lines like "0868 @1.5" (shot number, in-point)
  auto   - Claude reads the script and the shot log and picks (needs a Claude API key; costs a little per reel)
  set    - change one line's shot by hand"""
import csv, json, os, re
from core import Reel, die, say

VIDEO = ('.mov', '.mp4', '.m4v')


def footage(reel):
    folder = reel.p['footage']
    if not os.path.isdir(folder):
        die(f'Footage folder not found: {folder}')
    return sorted(f for f in os.listdir(folder) if f.lower().endswith(VIDEO) and not f.startswith('.'))


def resolve(reel, ref):
    """A shot number (0868), a file name, or a path inside the footage folder -> file name."""
    files = footage(reel)
    ref = os.path.basename(ref.strip())
    if ref in files:
        return ref
    hit = [f for f in files if re.search(rf'(^|[_-]){re.escape(ref)}(_SYNCED)?\.\w+$', f, re.I)]
    if len(hit) == 1:
        return hit[0]
    die(f'Could not find one clip matching "{ref}" in the footage folder ({len(hit)} matches).')


def parse_picks(reel, text):
    out = []
    for raw in text.splitlines():
        s = raw.strip()
        if not s or s.startswith('#'):
            continue
        m = re.search(r'file:\s*(.+?\.(?:mov|mp4|m4v))', s, re.I)          # Footage Browser format
        if m:
            t = re.search(r'([\d.]+)s\s*(?:→|->)\s*([\d.]+)s', s)
            out.append({'file': resolve(reel, m.group(1)), 'in': float(t.group(1)) if t else 0.0, 'why': 'your pick'})
            continue
        m = re.match(r'(?:\d+[.)]\s+)?(\S+?)(?:\s*@\s*([\d.]+))?(?:\s+(stab\w*))?\s*(?:#.*)?$', s)  # "0868 @1.5 stabilise"
        if not m:
            die(f'Could not read this pick: {s}')
        out.append({'file': resolve(reel, m.group(1)), 'in': float(m.group(2) or 0), 'why': 'your pick',
                    'stabilise': bool(m.group(3))})
    return out


def apply(reel, picks):
    lines = reel.p['lines']
    if len(picks) != len(lines):
        say(f'! {len(picks)} shots for {len(lines)} script lines: extra shots are dropped, missing lines reuse the last shot.')
    shots = []
    for i, _ in enumerate(lines):
        p = picks[min(i, len(picks) - 1)]
        shots.append({'line': i, 'file': p['file'], 'in': round(float(p.get('in', 0)), 2),
                      'stabilise': bool(p.get('stabilise')), 'why': p.get('why', '')})
    reel.p['shots'] = shots
    reel.done('shots')
    for s in shots:
        say(f"  {s['line'] + 1:>2}. {lines[s['line']][:48]:<48} → {s['file']} @{s['in']}s" + ('  (stabilise)' if s['stabilise'] else ''))


def picks_cmd(reel, path):
    apply(reel, parse_picks(reel, open(path).read()))


def set_cmd(reel, line, ref, inpoint, stab):
    n = len(reel.p['lines'])
    if not 1 <= line <= n:
        die(f'There is no line {line} (the script has {n}).')
    shots = (reel.p.get('shots') or []) + [None] * n
    reel.p['shots'] = shots = shots[:n]
    if shots[line - 1] is None:
        if not ref:
            die(f'Line {line} has no clip yet: choose one.')
        shots[line - 1] = {'line': line - 1, 'file': '', 'in': 0.0, 'stabilise': False, 'why': ''}
    s = shots[line - 1]
    if ref:
        s['file'] = resolve(reel, ref)
    if inpoint is not None:
        s['in'] = inpoint
    if stab is not None:
        s['stabilise'] = stab
    s['why'] = 'your change'
    if any(x is None for x in shots):   # some lines still need a clip
        reel.p['steps']['shots'] = None
        reel.save()
        return say(f"  {line}. → {s['file']} @{s['in']}s  ({sum(x is None for x in shots)} lines still need a clip)")
    reel.done('shots')
    say(f"  {line}. → {s['file']} @{s['in']}s" + ('  (stabilise)' if s['stabilise'] else ''))


# ---------- Claude picks
def catalog(reel, log_path):
    """What Claude reads about each clip: the shot log's description, else the descriptive file name."""
    files = footage(reel)
    rows = {}
    # a Shot_Log.csv inside the footage folder (made by "reel label", or your own) wins over the one in Settings
    for p in (log_path, os.path.join(reel.p['footage'], 'Shot_Log.csv')):
        if p and os.path.exists(p):
            for r in csv.DictReader(open(p, encoding='utf-8-sig')):
                for n in (r.get('new_name'), r.get('original_name')):
                    if n:
                        rows[n] = r
    out = []
    for f in files:
        r = rows.get(f, {})
        out.append({'file': f, 'about': r.get('description') or re.sub(r'[_-]+', ' ', os.path.splitext(f)[0]),
                    'tags': r.get('tags', ''), 'seconds': r.get('duration_s', ''), 'people': r.get('people', ''),
                    'stars': r.get('stars', '')})
    return out


SCHEMA = {
    'type': 'object',
    'properties': {'shots': {'type': 'array', 'items': {
        'type': 'object',
        'properties': {'line': {'type': 'integer'}, 'file': {'type': 'string'}, 'in': {'type': 'number'},
                       'stabilise': {'type': 'boolean'}, 'why': {'type': 'string'}},
        'required': ['line', 'file', 'in', 'stabilise', 'why'], 'additionalProperties': False}}},
    'required': ['shots'], 'additionalProperties': False,
}


def auto_cmd(reel, log_path):
    import anthropic  # only this step needs it
    cat = catalog(reel, log_path)
    lines = reel.p['lines']
    prompt = (
        'You are picking b-roll for a vertical travel reel. The voiceover is the script below, one shot per line.\n'
        'For every line pick the clip that best shows what is being said (literally or as a feeling), from the clip list only.\n'
        'Avoid using the same clip twice unless the list is too short. Prefer variety of places and framing, '
        'and a strong first shot. "in" is the second in the clip to start from (0 if unsure). '
        'Set "stabilise" true only for clips that are likely handheld and moving (walking, driving POV, hikes). '
        '"why" is a few words.\n\n'
        'SCRIPT LINES (index: text):\n' + '\n'.join(f'{i}: {t}' for i, t in enumerate(lines)) +
        '\n\nCLIPS (JSON):\n' + json.dumps(cat, ensure_ascii=False))
    client = anthropic.Anthropic()
    say(f'Asking Claude to match {len(lines)} lines to {len(cat)} clips…')
    try:
        r = client.beta.messages.create(
            model='claude-opus-5-5', max_tokens=16000, betas=['server-side-fallback-2026-07-01'], fallbacks='default',
            output_config={'effort': 'medium', 'format': {'type': 'json_schema', 'schema': SCHEMA}},
            messages=[{'role': 'user', 'content': prompt}])
    except anthropic.AuthenticationError:
        die('The Claude API key was not accepted. Pick shots yourself with: reel shots --picks picks.txt')
    except anthropic.APIConnectionError:
        die('Could not reach Claude (no internet?). Pick shots yourself with: reel shots --picks picks.txt')
    except anthropic.APIStatusError as e:
        die(f'Claude API error {e.status_code}: {e.message}')
    if r.stop_reason == 'refusal':
        die('Claude declined this request. Pick shots yourself with: reel shots --picks picks.txt')
    data = json.loads(next(b.text for b in r.content if b.type == 'text'))
    files = {c['file'] for c in cat}
    by_line = {s['line']: s for s in data['shots'] if s['file'] in files}
    picks = [by_line.get(i) or {'file': cat[0]['file'], 'in': 0, 'why': 'no match: placeholder'} for i in range(len(lines))]
    u = r.usage
    say(f'Claude used {u.input_tokens:,} input + {u.output_tokens:,} output tokens '
        f'(about ${(u.input_tokens * 4 + u.output_tokens * 20) / 1e6:.2f} at Opus 5.5 list price).')
    apply(reel, picks)
