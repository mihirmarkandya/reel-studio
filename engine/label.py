"""Label a footage folder so Reel Studio (and its Shot assistant) know what is in every clip.

  reel label check FOLDER            how many clips already have a description
  reel label scan  FOLDER            contact sheets of the clips that still need one (for Claude to look at)
  reel label merge FOLDER file.json  write the descriptions into FOLDER/Shot_Log.csv

Original clips are never renamed, moved or changed. The log is keyed by each clip's real file name, so what Reel Studio
reads is always what is in the folder. Work files live in FOLDER/_labels (ignored by Reel Studio).
"""
import csv, datetime, json, os, re, shutil, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor

from core import die, find_ffmpeg, say

VIDEO = ('.mov', '.mp4', '.m4v')
# the same columns as the log Mihir and Aparika already use, so both tools read each other's logs
COLUMNS = ['new_name', 'original_name', 'type', 'date', 'time', 'place', 'people', 'shot', 'shots_in_clip', 'start_s',
           'end_s', 'description', 'tags', 'duration_s', 'resolution', 'fps', 'stars', 'status', 'notes', 'used_in']
PER_SHEET, COLS, ROWS, FRAME = 18, 3, 6, 160
FONTS = ['/System/Library/Fonts/Supplemental/Arial.ttf', '/System/Library/Fonts/Helvetica.ttc', '/Library/Fonts/Arial.ttf']
TONEMAP = 'zscale=t=linear:npl=203,tonemap=hable,zscale=t=bt709:m=bt709:r=tv,'   # iPhone HDR → normal-looking frames


def out(obj):
    print('@@JSON ' + json.dumps(obj, ensure_ascii=False), flush=True)


def videos(folder):
    return sorted(f for f in os.listdir(folder) if f.lower().endswith(VIDEO) and not f.startswith('.')
                  and os.path.isfile(os.path.join(folder, f)))


def log_file(folder):
    return os.path.join(folder, 'Shot_Log.csv')


def read_log(folder):
    """-> (fieldnames, rows). Keeps whatever columns the file already has."""
    p = log_file(folder)
    if not os.path.exists(p):
        return list(COLUMNS), []
    with open(p, encoding='utf-8-sig', newline='') as fh:
        rd = csv.DictReader(fh)
        return list(rd.fieldnames or COLUMNS), list(rd)


def described(rows):
    """Names of clips that have a description (matched by the name in the log or the original name)."""
    names = set()
    for r in rows:
        if (r.get('description') or '').strip():
            names.update(n for n in (r.get('new_name'), r.get('original_name')) if n)
    return names


def check(folder):
    if not os.path.isdir(folder):
        die(f'Folder not found: {folder}')
    files = videos(folder)
    _, rows = read_log(folder)
    done = described(rows)
    todo = [f for f in files if f not in done]
    return {'found': os.path.exists(log_file(folder)), 'clips': len(files), 'described': len(files) - len(todo),
            'missing': len(todo), 'missing_names': todo[:20], 'log': log_file(folder)}


def check_cmd(folder):
    c = check(folder)
    say(f"{c['clips']} clips · {c['described']} described · {c['missing']} still need a description"
        + ('' if c['found'] else ' (no Shot_Log.csv yet)'))
    out(c)


# ---------- reading a clip
def meta(path):
    """Length, size, frame rate, HDR and when it was filmed, from ffmpeg's own report."""
    t = subprocess.run([find_ffmpeg(), '-hide_banner', '-i', path], capture_output=True, text=True,
                       stdin=subprocess.DEVNULL).stderr
    d = re.search(r'Duration: (\d+):(\d+):([\d.]+)', t)
    v = re.search(r'Stream #\S+: Video: ([^\n]+)', t)
    sz = re.search(r', (\d{2,5})x(\d{2,5})', v.group(1)) if v else None
    fps = re.search(r'([\d.]+) fps', v.group(1)) if v else None
    when = None
    for pat in (r'com\.apple\.quicktime\.creationdate\s*:\s*(\S+)', r'creation_time\s*:\s*(\S+)'):
        m = re.search(pat, t)
        if m:
            try:
                dt = datetime.datetime.fromisoformat(m.group(1).replace('Z', '+00:00').replace('+0530', '+05:30'))
                when = dt.astimezone().replace(tzinfo=None) if m.re.pattern.startswith('creation_time') else dt.replace(tzinfo=None)
                break
            except ValueError:
                pass
    if not when:
        when = datetime.datetime.fromtimestamp(os.path.getmtime(path))
    rot = re.search(r'rotation of (-?[\d.]+)', t)
    w, h = (int(sz.group(1)), int(sz.group(2))) if sz else (0, 0)
    if rot and abs(round(float(rot.group(1)))) % 180 == 90:
        w, h = h, w
    return {'duration': int(d.group(1)) * 3600 + int(d.group(2)) * 60 + float(d.group(3)) if d else 0,
            'w': w, 'h': h, 'fps': float(fps.group(1)) if fps else 0,
            'hdr': bool(v and re.search(r'arib-std-b67|smpte2084', v.group(1))),
            'date': when.strftime('%Y-%m-%d'), 'time': when.strftime('%H:%M')}


# ---------- scan: contact sheets for Claude to look at
def cell(ff, path, m, num, dst, font):
    """One clip: 3 frames (near the start, middle, near the end) side by side, numbered."""
    d = max(m['duration'], 0.2)
    times = [min(d * f, max(0, d - 0.1)) for f in (0.05, 0.5, 0.95)]
    args = [ff, '-loglevel', 'error', '-y']
    for t in times:
        args += ['-ss', f'{t:.2f}', '-i', path]
    tone = TONEMAP if m['hdr'] else ''
    fit = f'scale={FRAME}:{FRAME}:force_original_aspect_ratio=decrease,pad={FRAME}:{FRAME}:(ow-iw)/2:(oh-ih)/2:black,setsar=1'
    fc = ';'.join(f'[{i}:v]{tone}{fit}[f{i}]' for i in range(3)) + ';[f0][f1][f2]hstack=3[row]'
    label = f"{num}  {m['duration']:.0f}s".replace(':', r'\:')
    if font:
        fc += f";[row]drawtext=fontfile={font}:text='{label}':x=4:y=4:fontsize=20:fontcolor=white:box=1:boxcolor=black@0.7:boxborderw=3[o]"
    else:
        fc += ';[row]null[o]'
    r = subprocess.run(args + ['-filter_complex', fc, '-map', '[o]', '-frames:v', '1', '-q:v', '3', dst],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
    return r.returncode == 0 and os.path.exists(dst)


def scan_cmd(folder, limit=None):
    check(folder)   # also stops early if the folder is missing
    done = described(read_log(folder)[1])
    todo = [f for f in videos(folder) if f not in done]
    if limit:
        todo = todo[:limit]
    work = os.path.join(folder, '_labels')
    shutil.rmtree(os.path.join(work, 'sheets'), ignore_errors=True)
    tmp = os.path.join(work, 'tmp'); shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(os.path.join(work, 'sheets')); os.makedirs(tmp)
    if not todo:
        say('Every clip already has a description. Nothing to do.')
        return out({'todo': 0, 'sheets': [], 'work': work})
    ff = find_ffmpeg()
    font = next((f for f in FONTS if os.path.exists(f)), None)
    say(f'Reading {len(todo)} clips…')
    clips = []
    with ThreadPoolExecutor(4) as ex:
        metas = list(ex.map(lambda f: meta(os.path.join(folder, f)), todo))
    for n, (f, m) in enumerate(zip(todo, metas), 1):
        clips.append({'id': n, 'file': f, **m})
    say('Making contact sheets…')

    def one(c):
        k = (c['id'] - 1) // PER_SHEET + 1
        os.makedirs(os.path.join(tmp, f'{k:02d}'), exist_ok=True)
        dst = os.path.join(tmp, f'{k:02d}', f"c{(c['id'] - 1) % PER_SHEET + 1:02d}.jpg")
        c['ok'] = cell(ff, os.path.join(folder, c['file']), c, c['id'], dst, font)
        if not c['ok']:   # keep the grid in order: a grey tile where an unreadable clip would be
            subprocess.run([ff, '-loglevel', 'error', '-y', '-f', 'lavfi', '-i', f'color=c=0x333333:s={FRAME * 3}x{FRAME}',
                            '-frames:v', '1', dst], capture_output=True, stdin=subprocess.DEVNULL)
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, clips))
    sheets = []
    for k in sorted(os.listdir(tmp)):
        d = os.path.join(tmp, k)
        sh = os.path.join(work, 'sheets', f'sheet_{k}.jpg')
        subprocess.run([ff, '-loglevel', 'error', '-y', '-framerate', '1', '-i', os.path.join(d, 'c%02d.jpg'), '-vf',
                        f'tile={COLS}x{ROWS}', '-frames:v', '1', '-q:v', '3', sh], capture_output=True, stdin=subprocess.DEVNULL)
        if os.path.exists(sh):
            lo, hi = (int(k) - 1) * PER_SHEET + 1, min(int(k) * PER_SHEET, len(clips))
            sheets.append({'sheet': sh, 'clips': f'{lo}-{hi}'})
    shutil.rmtree(tmp, ignore_errors=True)
    bad = [c['file'] for c in clips if not c.get('ok')]
    json.dump(clips, open(os.path.join(work, 'todo.json'), 'w'), indent=1)
    say(f'{len(clips)} clips → {len(sheets)} sheets in {work}/sheets')
    for s in sheets:
        say(f"  {s['sheet']}   (clips {s['clips']})")
    if bad:
        say(f'  could not read: {", ".join(bad[:5])}{"…" if len(bad) > 5 else ""}')
    out({'todo': len(clips), 'sheets': sheets, 'work': work, 'todo_file': os.path.join(work, 'todo.json'), 'unreadable': bad})


# ---------- merge: Claude's descriptions → Shot_Log.csv
def merge_cmd(folder, path, overwrite=False):
    if not os.path.exists(path):
        die(f'Descriptions file not found: {path}')
    try:
        items = json.load(open(path, encoding='utf-8'))
    except ValueError as e:
        die(f'That file is not valid JSON ({e}).')
    if isinstance(items, dict):
        items = items.get('clips') or items.get('items') or []
    todo_path = os.path.join(folder, '_labels', 'todo.json')
    todo = {c['id']: c for c in json.load(open(todo_path))} if os.path.exists(todo_path) else {}
    by_file = {c['file']: c for c in todo.values()}
    files = set(videos(folder))
    fields, rows = read_log(folder)
    for col in COLUMNS:
        if col not in fields:
            fields.append(col)
    index = {}
    for r in rows:
        for n in (r.get('new_name'), r.get('original_name')):
            if n:
                index.setdefault(n, r)
    added = updated = skipped = 0
    problems = []
    for it in items:
        c = todo.get(it.get('id')) if it.get('id') is not None else by_file.get(it.get('file'))
        name = c['file'] if c else it.get('file')
        text = (it.get('description') or '').strip()
        if not name or name not in files:
            problems.append(f"unknown clip: {it.get('id') or it.get('file')}"); continue
        if not text:
            problems.append(f'no description for {name}'); continue
        tags = it.get('tags') or ''
        tags = ', '.join(tags) if isinstance(tags, list) else tags
        r = index.get(name)
        if r is not None:
            if (r.get('description') or '').strip() and not overwrite:
                skipped += 1; continue
            r['description'] = text
            for k in ('tags', 'people', 'place'):
                v = tags if k == 'tags' else (it.get(k) or '')
                if v:
                    r[k] = v
            updated += 1
            continue
        m = c or meta(os.path.join(folder, name))
        r = {k: '' for k in fields}
        r.update({'new_name': name, 'original_name': name, 'type': 'video', 'date': m['date'], 'time': m['time'],
                  'place': it.get('place') or '', 'people': it.get('people') or '', 'shots_in_clip': 1,
                  'description': text, 'tags': tags, 'duration_s': round(m['duration'], 1),
                  'resolution': f"{m['w']}x{m['h']}", 'fps': round(m['fps'], 2) if m['fps'] else '', 'status': 'unused'})
        rows.append(r); index[name] = r; added += 1
    if added or updated:
        p = log_file(folder)
        if os.path.exists(p):
            bk = os.path.join(folder, '_labels', 'backup'); os.makedirs(bk, exist_ok=True)
            shutil.copy2(p, os.path.join(bk, f'Shot_Log_{time.strftime("%Y%m%d_%H%M%S")}.csv'))
        rows.sort(key=lambda r: (r.get('date') or '', r.get('time') or '', r.get('new_name') or ''))
        tmp = p + '.tmp'
        with open(tmp, 'w', encoding='utf-8', newline='') as fh:
            w = csv.DictWriter(fh, fieldnames=fields, extrasaction='ignore'); w.writeheader(); w.writerows(rows)
        os.replace(tmp, p)
    c = check(folder)
    say(f"Shot_Log.csv: {added} added, {updated} updated, {skipped} left as they were. "
        f"{c['described']} of {c['clips']} clips described.")
    for pr in problems[:10]:
        say('  ! ' + pr)
    out({**c, 'added': added, 'updated': updated, 'skipped': skipped, 'problems': problems})


def dispatch(x):
    folder = os.path.abspath(os.path.expanduser(x.folder))
    if x.what == 'check':
        check_cmd(folder)
    elif x.what == 'scan':
        scan_cmd(folder, x.limit)
    else:
        merge_cmd(folder, os.path.expanduser(x.file), x.overwrite)
