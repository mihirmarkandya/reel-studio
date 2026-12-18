"""Small JSON commands the app window uses (list reels, footage catalog, edit the script, Shot assistant)."""
import json, os
from core import Reel, STEPS, die, find_ffmpeg, say, settings


def out(obj):
    print('@@JSON ' + json.dumps(obj, ensure_ascii=False), flush=True)


def info_cmd():
    s = settings()
    out({'settings': s, 'ffmpeg': find_ffmpeg(), 'steps': STEPS,
         'has_key': bool(os.environ.get('ANTHROPIC_API_KEY') or os.path.exists(os.path.expanduser('~/.config/anthropic')))})


def list_cmd():
    root = settings()['reels_folder']
    reels = []
    for group in ('In Progress', 'Done'):
        d = os.path.join(root, group)
        if not os.path.isdir(d):
            continue
        for f in sorted(os.listdir(d), reverse=True):
            pj = os.path.join(d, f, 'project.json')
            if os.path.exists(pj):
                try:
                    p = json.load(open(pj))
                except Exception:
                    continue
                reels.append({'dir': os.path.join(d, f), 'group': group, 'name': p.get('name'), 'steps': p.get('steps', {}),
                              'lines': len(p.get('lines', [])), 'updated': p.get('updated') or p.get('created')})
    out({'reels': reels})


def show_cmd(reel):
    out({'dir': reel.dir, 'project': reel.p})


def footage_cmd(reel):
    from shots import catalog
    out({'folder': reel.p['footage'], 'clips': catalog(reel, settings()['shot_log'])})


def splitscript_cmd(path):
    """Preview: how a pasted script turns into shots."""
    from core import split_lines
    out({'lines': split_lines(open(path, encoding='utf-8').read())})


def owner_cmd(reel, who):
    """Whose reel it is: Mihir, Aparika or anyone. Clips showing the other person are left out of picks and suggestions."""
    reel.p['owner'] = '' if who.lower() in ('anyone', 'none', '') else who.capitalize()
    reel.save()
    say(f"This is {reel.p['owner'] + chr(39) + 's reel' if reel.p['owner'] else 'a reel for anyone'}.")


def script_cmd(reel, path):
    """New script lines. Shots stay with their line number; the voice is re-timed if there is one."""
    from core import split_lines
    lines = split_lines(open(path, encoding='utf-8').read())
    if not lines:
        die('The script is empty.')
    reel.p['lines'] = lines
    with open(reel.path('script.txt'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    shots = reel.p.get('shots') or []
    if shots:
        # lines keep the shot they had; new lines start empty (never a copy of the last clip)
        reel.p['shots'] = [dict(shots[i], line=i) if i < len(shots) and shots[i] else None for i in range(len(lines))]
    reel.done('script')
    if shots and all(reel.p['shots']):
        reel.done('shots')
    elif shots:
        reel.p['steps']['shots'] = None
        reel.save()
    if reel.p.get('voice') and os.path.exists(reel.path(reel.p['voice']['file'])):
        import voice
        voice.finish(reel)
    say(f'Script saved: {len(lines)} lines.')


SUGGEST = {
    'type': 'object',
    'properties': {'options': {'type': 'array', 'items': {
        'type': 'object',
        'properties': {'clip': {'type': 'integer'}, 'in': {'type': 'number'}, 'why': {'type': 'string'}},
        'required': ['clip', 'in', 'why'], 'additionalProperties': False}},
        'reply': {'type': 'string'}},
    'required': ['options', 'reply'], 'additionalProperties': False,
}

ASSISTANT_RULES = (
    'You help pick b-roll for a vertical travel reel. Each request gives the script, the line being fixed, the clip now on '
    "it, and the creator's note on why it doesn't work. Offer exactly 3 different clips from the list that fit the line's "
    'meaning and feeling better (literal or metaphorical). Avoid the current clip, and prefer clips not already used '
    'elsewhere. "clip" is the clip number from the list. "in" is the second to start from (0 if unsure). "why" is one short '
    'sentence. "reply" is one or two plain sentences to the creator. If nothing in the footage really fits, say so in '
    '"reply" and suggest what kind of shot would (a text card, a photo or a new clip), still giving the 3 closest.')


def suggest_cmd(reel, line, note):
    """Shot assistant: you say why a shot isn't working, Claude offers 3 other clips (needs a Claude API key)."""
    import anthropic
    from shots import clip_list, usable
    i = line - 1
    lines, shots = reel.p['lines'], reel.p.get('shots') or []
    cat = usable(reel, settings()['shot_log'])
    num = {c['file']: n for n, c in enumerate(cat, 1)}
    cur = shots[i]['file'] if i < len(shots) and shots[i] else None
    used = sorted({num[s['file']] for s in shots if s and s['line'] != i and s['file'] in num})
    hist = reel.p.setdefault('assistant', {}).setdefault(str(i), [])
    prompt = ('SCRIPT:\n' + '\n'.join(f'{n + 1}: {t}' for n, t in enumerate(lines)) +
              f'\n\nLINE TO FIX: {line}: {lines[i]}\nCURRENT CLIP: {num.get(cur, "none")}\n'
              + ('EARLIER NOTES ON THIS LINE:\n' + '\n'.join(f'- {h["note"]}' for h in hist[-4:]) + '\n' if hist else '')
              + f'NOTE NOW: {note}\nCLIPS USED ELSEWHERE: {used}')
    # rules + clip list never change between questions, so they are cached: later questions read them at a tenth of the price
    system = [{'type': 'text', 'text': ASSISTANT_RULES}, {'type': 'text', 'text': clip_list(cat), 'cache_control': {'type': 'ephemeral'}}]
    try:
        r = anthropic.Anthropic().beta.messages.create(
            model='claude-opus-5-5', max_tokens=2000, betas=['server-side-fallback-2026-07-01'], fallbacks='default',
            output_config={'effort': 'low', 'format': {'type': 'json_schema', 'schema': SUGGEST}},
            system=system, messages=[{'role': 'user', 'content': prompt}])
    except anthropic.AuthenticationError:
        die('The Claude API key was not accepted.')
    except anthropic.APIConnectionError:
        die('Could not reach Claude (no internet?).')
    except anthropic.APIStatusError as e:
        die(f'Claude API error {e.status_code}: {e.message}')
    if r.stop_reason == 'refusal':
        die('Claude declined this request.')
    data = json.loads(next(b.text for b in r.content if b.type == 'text'))
    data['options'] = [{'file': cat[o['clip'] - 1]['file'], 'in': o['in'], 'why': o['why']}
                       for o in data['options'] if 1 <= o['clip'] <= len(cat)][:3]
    u = r.usage
    data['cost'] = round((u.input_tokens * 4 + (u.cache_creation_input_tokens or 0) * 5 + (u.cache_read_input_tokens or 0) * 0.4
                          + u.output_tokens * 20) / 1e6, 3)
    data['tokens'] = {'in': u.input_tokens, 'cache_write': u.cache_creation_input_tokens, 'cache_read': u.cache_read_input_tokens, 'out': u.output_tokens}
    hist.append({'note': note, 'reply': data['reply'], 'options': data['options']})
    reel.save()
    out(data)


def checkkey_cmd():
    """Checks the Claude API key with a free request (lists one model)."""
    import anthropic
    try:
        anthropic.Anthropic().models.list(limit=1)
    except anthropic.AuthenticationError:
        die('Claude did not accept this key. Check it in console.anthropic.com > API Keys.')
    except anthropic.PermissionDeniedError:
        die('This key is not allowed to use the API.')
    except anthropic.APIConnectionError:
        die('Could not reach Claude (no internet?).')
    except anthropic.APIStatusError as e:
        die(f'Claude API error {e.status_code}: {e.message}')
    except anthropic.AnthropicError as e:
        die(f'No Claude API key: add one in Settings. ({e})')
    out({'ok': True})
