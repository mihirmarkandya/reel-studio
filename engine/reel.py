#!/usr/bin/env python3
"""Reel Studio engine: script → finished reel. Run `reel --help`, or `reel make` for everything up to captions."""
import argparse, json, os, shutil, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core import LABEL, OWNERS, STEPS, Reel, die, finder_tag, say, settings, slug, split_lines  # noqa: E402


def new_cmd(name, script, footage, owner=''):
    if not os.path.exists(script):
        die(f'Script not found: {script}')
    if not os.path.isdir(footage):
        die(f'Footage folder not found: {footage}')
    lines = split_lines(open(script, encoding='utf-8').read())
    if not lines:
        die('The script is empty.')
    base = os.path.join(settings()['reels_folder'], 'In Progress')
    folder = os.path.join(base, f"{time.strftime('%Y-%m-%d')} {slug(name)}")
    if os.path.exists(folder):
        die(f'A reel folder already exists: {folder}')
    for sub in ('voice', 'work', 'captions', 'music'):
        os.makedirs(os.path.join(folder, sub))
    open(os.path.join(folder, 'script.txt'), 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
    p = {'version': 1, 'name': slug(name), 'created': time.strftime('%Y-%m-%d %H:%M'), 'footage': os.path.abspath(footage),
         'script': 'script.txt', 'lines': lines, 'owner': owner or '', 'shots': [], 'voice': None, 'timing': [], 'colour': {'look': 'natural'},
         'music': None, 'steps': {s: None for s in STEPS}, 'outputs': {}}
    json.dump(p, open(os.path.join(folder, 'project.json'), 'w'), indent=1, ensure_ascii=False)
    r = Reel(folder)
    r.done('script')
    say(f'New reel "{r.name}"' + (f' ({owner}\'s reel)' if owner else '') + f' with {len(lines)} shots:\n  {folder}')
    return r


def status_cmd(reel):
    say(f'{reel.name}  ({reel.dir})')
    for s in STEPS:
        say(f"  {'✓' if reel.is_done(s) else '·'} {LABEL[s]:<11} {reel.p['steps'].get(s) or ''}")
    if reel.p.get('outputs', {}).get('final'):
        say(f"  Finished: {reel.p['outputs']['final']}")


def main():
    ap = argparse.ArgumentParser(prog='reel', description='Reel Studio: script → finished 1080×1920 reel. '
                                 'Original footage is only ever read.')
    sub = ap.add_subparsers(dest='cmd', required=True)
    a = sub.add_parser('new', help='start a reel from a script and a footage folder (a pasted paragraph is split into shots)')
    a.add_argument('name'); a.add_argument('--script', required=True); a.add_argument('--footage', required=True)
    a.add_argument('--owner', choices=list(OWNERS), default='', help="whose reel: clips showing the other person are left out")

    a = sub.add_parser('make', help='new reel → shots → voice → rough cut → stabilise → colour, then opens captions')
    a.add_argument('name'); a.add_argument('--script', required=True); a.add_argument('--footage', required=True)
    a.add_argument('--owner', choices=list(OWNERS), default='', help="whose reel: clips showing the other person are left out")
    g = a.add_mutually_exclusive_group(required=True)
    g.add_argument('--picks', help='your shot picks (text file)'); g.add_argument('--auto', action='store_true', help='Claude picks shots')
    v = a.add_mutually_exclusive_group(required=True)
    v.add_argument('--voice', help='a recorded voiceover'); v.add_argument('--clone', action='store_true', help='make it in your voice')
    a.add_argument('--look', default='natural')

    for n, h in [('status', 'what is done'), ('roughcut', 'make the rough cut'), ('stabilise', 'stabilise the marked shots'),
                 ('captions', 'open the cut in Caption Studio')]:
        sub.add_parser(n, help=h).add_argument('reel')
    a = sub.add_parser('shots', help='pick shots'); a.add_argument('reel')
    g = a.add_mutually_exclusive_group(required=True)
    g.add_argument('--picks'); g.add_argument('--auto', action='store_true'); g.add_argument('--set', type=int, metavar='LINE')
    a.add_argument('--clip'); a.add_argument('--in', dest='inpoint', type=float)
    a.add_argument('--stabilise', action='store_true', default=None); a.add_argument('--no-stabilise', dest='stabilise', action='store_false')
    a = sub.add_parser('voice', help='bring in or make the voiceover'); a.add_argument('reel')
    g = a.add_mutually_exclusive_group(required=True); g.add_argument('--file'); g.add_argument('--clone', action='store_true')
    a = sub.add_parser('colour', help='colour look'); a.add_argument('reel'); a.add_argument('--look')
    a = sub.add_parser('music', help='add a song you choose (or "none")'); a.add_argument('reel'); a.add_argument('file')
    a.add_argument('--volume', type=float, default=0.25); a.add_argument('--start', type=float, default=0)
    a = sub.add_parser('export', help='final 1080×1920 to your finished folder'); a.add_argument('reel')
    a.add_argument('--no-captions', action='store_true')

    a = sub.add_parser('label', help='label a footage folder: check | scan (contact sheets) | merge (descriptions → Shot_Log.csv)')
    a.add_argument('what', choices=['check', 'scan', 'merge']); a.add_argument('folder')
    a.add_argument('file', nargs='?'); a.add_argument('--limit', type=int); a.add_argument('--overwrite', action='store_true')
    a = sub.add_parser('owner', help="whose reel it is: Mihir, Aparika or anyone"); a.add_argument('reel'); a.add_argument('who')
    sub.add_parser('splitscript', help='preview how a script is split into shots (JSON)').add_argument('file')
    sub.add_parser('checkkey', help='check the Claude API key (free)')
    sub.add_parser('info', help='settings (JSON, for the app)'); sub.add_parser('list', help='all reels (JSON)')
    for n in ('show', 'footage'):
        sub.add_parser(n, help='(JSON, for the app)').add_argument('reel')
    a = sub.add_parser('script', help='replace the script lines'); a.add_argument('reel'); a.add_argument('--file', required=True)
    a = sub.add_parser('suggest', help='Shot assistant: 3 other clips for a line (needs a Claude API key)')
    a.add_argument('reel'); a.add_argument('--line', type=int, required=True); a.add_argument('--note', required=True)

    x = ap.parse_args()
    import app_api, cut, finish, shots, voice
    if x.cmd == 'info':
        return app_api.info_cmd()
    if x.cmd == 'checkkey':
        return app_api.checkkey_cmd()
    if x.cmd == 'splitscript':
        return app_api.splitscript_cmd(x.file)
    if x.cmd == 'label':
        import label
        if x.what == 'merge' and not x.file:
            die('Say which descriptions file to merge: reel label merge FOLDER descriptions.json')
        return label.dispatch(x)
    if x.cmd == 'list':
        return app_api.list_cmd()
    if x.cmd == 'new':
        return new_cmd(x.name, x.script, x.footage, x.owner)
    if x.cmd == 'make':
        r = new_cmd(x.name, x.script, x.footage, x.owner)
        say('\n— Shots'); shots.auto_cmd(r, settings()['shot_log']) if x.auto else shots.picks_cmd(r, x.picks)
        say('\n— Voice'); voice.clone_cmd(r) if x.clone else voice.import_cmd(r, x.voice)
        say('\n— Rough cut'); cut.roughcut_cmd(r)
        say('\n— Stabilise'); cut.stabilise_cmd(r)
        say('\n— Colour'); cut.colour_cmd(r, x.look)
        say('\n— Captions'); finish.captions_open_cmd(r)
        return
    r = Reel(x.reel)
    if x.cmd == 'status': status_cmd(r)
    elif x.cmd == 'show': app_api.show_cmd(r)
    elif x.cmd == 'footage': app_api.footage_cmd(r)
    elif x.cmd == 'owner': app_api.owner_cmd(r, x.who)
    elif x.cmd == 'script': app_api.script_cmd(r, x.file)
    elif x.cmd == 'suggest': app_api.suggest_cmd(r, x.line, x.note)
    elif x.cmd == 'shots':
        if x.picks: shots.picks_cmd(r, x.picks)
        elif x.auto: shots.auto_cmd(r, settings()['shot_log'])
        else: shots.set_cmd(r, x.set, x.clip, x.inpoint, x.stabilise)
    elif x.cmd == 'voice': voice.clone_cmd(r) if x.clone else voice.import_cmd(r, x.file)
    elif x.cmd == 'roughcut': cut.roughcut_cmd(r)
    elif x.cmd == 'stabilise': cut.stabilise_cmd(r)
    elif x.cmd == 'colour': cut.colour_cmd(r, x.look)
    elif x.cmd == 'captions': finish.captions_open_cmd(r)
    elif x.cmd == 'music': finish.music_cmd(r, x.file, x.volume, x.start)
    elif x.cmd == 'export': finish.export_cmd(r, x.no_captions)


if __name__ == '__main__':
    main()
