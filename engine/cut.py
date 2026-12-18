"""Rough cut, stabilise and colour. Every shot is made from the original clip, which is only ever read.
Pieces are 1080x1920, 30 fps, SDR (iPhone HDR is tone-mapped so it looks right everywhere)."""
import os
from concurrent.futures import ThreadPoolExecutor
from core import FPS, H, W, die, ff, probe, say

FIT = f'scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H}'
TONEMAP = ('zscale=t=linear:npl=203,format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=hable:desat=0,'
           'zscale=t=bt709:m=bt709:r=tv')

LOOKS = {   # simple, gentle colour looks
    'natural': '',
    'warm': 'colorbalance=rs=0.04:bs=-0.04:rm=0.03:bm=-0.03,eq=saturation=1.06',
    'cool': 'colorbalance=rs=-0.03:bs=0.04:rm=-0.02:bm=0.03',
    'punchy': 'eq=contrast=1.08:saturation=1.15',
    'soft film': 'curves=preset=lighter,eq=contrast=0.94:saturation=0.9,colorbalance=rh=0.03:bh=-0.02',
}


def plan(reel):
    """Each shot's source, in-point and length, from the shot list and the voice timing."""
    reel.need('shots', 'voice')
    folder = reel.p['footage']
    out = []
    for s, t in zip(reel.p['shots'], reel.p['timing']):
        src = os.path.join(folder, s['file'])
        if not os.path.exists(src):
            die(f'Clip missing: {src}')
        info = probe(src)
        n = round((t['end'] - t['start']) * FPS)
        need = n / FPS
        start = max(0.0, min(s['in'], info['duration'] - need - 0.05))   # move the in-point back if the clip is too short
        out.append(dict(i=s['line'], src=src, start=round(start, 3), frames=n, hdr=info['hdr'],
                        short=info['duration'] < need, stab=s.get('stabilise', False)))
    return out


def piece(reel, p, stab):
    os.makedirs(reel.path('work', 'pieces'), exist_ok=True)
    out = reel.path('work', 'pieces', f"{p['i'] + 1:02d}{'_stab' if stab else ''}.mp4")
    vf = [FIT] + ([TONEMAP] if p['hdr'] else []) + [f'fps={FPS}']
    if p['short']:
        vf.append('tpad=stop_mode=clone:stop_duration=30')   # hold the last frame if the clip runs out
    head = ['-ss', str(p['start']), '-i', p['src']]
    if stab:
        trf = out[:-4] + '.trf'
        ff(head + ['-vf', ','.join(vf + [f'vidstabdetect=shakiness=6:accuracy=15:result={trf}']),
                   '-frames:v', str(p['frames']), '-an', '-f', 'null', '-'])
        vf += [f'vidstabtransform=input={trf}:smoothing=20:optzoom=1:interpol=bicubic', 'unsharp=5:5:0.6']
    vf.append('format=yuv420p')
    ff(head + ['-vf', ','.join(vf), '-frames:v', str(p['frames']), '-an', '-c:v', 'libx264', '-preset', 'fast',
               '-crf', '17', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709', out])
    return out


def join(reel, pieces, name):
    lst = reel.path('work', 'pieces', 'list.txt')
    with open(lst, 'w') as f:
        for p in pieces:
            f.write(f"file '{p}'\n")
    out = reel.path('work', name)
    ff(['-f', 'concat', '-safe', '0', '-i', lst, '-i', reel.path(reel.p['voice']['file']),
        '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-af', 'apad', '-shortest',
        '-movflags', '+faststart', out])
    return out


def roughcut_cmd(reel):
    P = plan(reel)
    say(f'Making {len(P)} shots from the original clips…')
    with ThreadPoolExecutor(3) as ex:
        paths = list(ex.map(lambda p: piece(reel, p, False), P))
    out = join(reel, paths, 'rough_cut.mp4')
    reel.p['pieces'] = [os.path.relpath(p, reel.dir) for p in paths]
    short = [p['i'] + 1 for p in P if p['short']]
    reel.done('roughcut', roughcut='work/rough_cut.mp4')
    if short:
        say(f'! Clips shorter than their line (last frame held): lines {short}')
    say(f'Rough cut: {out}')


def stabilise_cmd(reel):
    reel.need('roughcut')
    P = plan(reel)
    pick = [p for p in P if p['stab']]
    paths = [reel.path(x) for x in reel.p['pieces']]
    if pick:
        say(f"Stabilising {len(pick)} shot(s): lines {[p['i'] + 1 for p in pick]}…")
        with ThreadPoolExecutor(2) as ex:
            for p, path in zip(pick, ex.map(lambda p: piece(reel, p, True), pick)):
                paths[p['i']] = path
    else:
        say('No shots are marked to stabilise (reel shots --set N --stabilise to mark one). Keeping the cut as it is.')
    out = join(reel, paths, 'stabilised.mp4')
    reel.done('stabilise', stabilised='work/stabilised.mp4')
    say(f'Stabilised cut: {out}')


def colour_cmd(reel, look):
    reel.need('stabilise')
    look = look or reel.p.get('colour', {}).get('look', 'natural')
    if look not in LOOKS:
        die(f'Unknown look "{look}". Choose from: {", ".join(LOOKS)}')
    src, out = reel.path('work', 'stabilised.mp4'), reel.path('work', 'colour.mp4')
    say(f'Colour look: {look}')
    if LOOKS[look]:
        ff(['-i', src, '-vf', LOOKS[look] + ',format=yuv420p', '-c:v', 'libx264', '-preset', 'fast', '-crf', '17',
            '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709', '-c:a', 'copy',
            '-movflags', '+faststart', out])
    else:
        ff(['-i', src, '-c', 'copy', out])
    reel.p['colour'] = {'look': look}
    reel.done('colour', colour='work/colour.mp4')
    say(f'Coloured cut: {out}')
