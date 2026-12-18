"""Captions (in Caption Studio, unchanged), music (a song you choose) and the final 1080x1920 export."""
import glob, os, shutil, subprocess, sys, time, urllib.request, webbrowser
from core import CAPTION_STUDIO, FPS, H, W, die, ff, finder_tag, probe, say, settings, unique


# ---------- captions: hand the coloured cut to Caption Studio
def caption_url():
    return f"http://localhost:{settings()['caption_port']}/"


def caption_running():
    try:
        urllib.request.urlopen(caption_url() + 'api/kits', timeout=1)
        return True
    except Exception:
        return False


def captions_open_cmd(reel):
    reel.need('colour')
    cap = reel.path('captions')
    os.makedirs(os.path.join(cap, 'finished'), exist_ok=True)
    video = os.path.join(cap, f'{reel.name}.mp4')
    shutil.copy2(reel.path('work', 'colour.mp4'), video)
    if not caption_running():
        # Caption Studio's own settings: where finished videos go and which port (same as its shareable copy)
        env = dict(os.environ, CAPTION_STUDIO_OUT=os.path.join(cap, 'finished'),
                   CAPTION_STUDIO_PORT=str(settings()['caption_port']))
        log = open(os.path.join(cap, 'caption-studio.log'), 'a')
        subprocess.Popen([sys.executable, os.path.join(CAPTION_STUDIO, 'server.py')], cwd=CAPTION_STUDIO, env=env,
                         stdout=log, stderr=log, start_new_session=True)
        for _ in range(40):
            if caption_running():
                break
            time.sleep(0.25)
        else:
            die('Caption Studio did not start; see captions/caption-studio.log')
    else:
        webbrowser.open(caption_url())
        say('! Caption Studio was already open; its finished videos go where that copy was told when it started.')
    subprocess.run(['pbcopy'], input='\n'.join(reel.p['lines']).encode())
    subprocess.run(['open', '-R', video])
    reel.p.setdefault('outputs', {})['captions_input'] = os.path.relpath(video, reel.dir)
    reel.save()
    say(f'''
Caption Studio is open at {caption_url()}
  1. Drag "{os.path.basename(video)}" (shown in Finder) onto it.
  2. Auto-caption: paste the script into its script box (it is on your clipboard), pick your kit, style as usual.
  3. Export MP4. It lands in this reel's captions/finished folder.
Then run:  reel export "{reel.dir}"''')


def captions_collect(reel):
    found = sorted(glob.glob(reel.path('captions', 'finished', '*.mp4')), key=os.path.getmtime)
    if not found:
        return False
    newest = found[-1]
    if reel.p.get('outputs', {}).get('captions') != os.path.relpath(newest, reel.dir) or not reel.is_done('captions'):
        reel.done('captions', captions=os.path.relpath(newest, reel.dir))
        say(f'Using the captioned video: {os.path.basename(newest)}')
    return True


# ---------- music: only a song you bring
def music_cmd(reel, path, volume, start):
    if path in ('none', 'off'):
        reel.p['music'] = None
        reel.save()
        return say('Music removed.')
    if not os.path.exists(path):
        die(f'Not found: {path}')
    os.makedirs(reel.path('music'), exist_ok=True)
    dst = reel.path('music', os.path.basename(path))
    shutil.copy2(path, dst)
    reel.p['music'] = {'file': os.path.relpath(dst, reel.dir), 'volume': volume, 'start': start}
    reel.done('music')
    say(f'Music set: {os.path.basename(path)} (volume {volume}, from {start}s). It dips under the voice automatically.')


# ---------- export
def export_cmd(reel, skip_captions):
    reel.need('colour')
    if not captions_collect(reel):
        if not skip_captions:
            die('No captioned video yet. Finish it in Caption Studio (reel captions), or export without: --no-captions')
        say('Exporting without captions.')
    src = reel.path(reel.p['outputs']['captions']) if reel.is_done('captions') else reel.path('work', 'colour.mp4')
    info = probe(src)
    vf = f'scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},fps={FPS}'
    if info['hdr']:  # Caption Studio keeps HDR when its input is HDR; ours is SDR, this is a safety net
        vf += ',zscale=t=linear:npl=203,format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv'
    vf += ',format=yuv420p'
    m = reel.p.get('music')
    args = ['-i', src]
    if m:
        args += ['-ss', str(m.get('start', 0)), '-i', reel.path(m['file'])]
        af = (f"[1:a]volume={m.get('volume', 0.25)},aformat=channel_layouts=stereo[mu];"
              "[0:a]aformat=channel_layouts=stereo,asplit[v1][v2];"
              "[mu][v1]sidechaincompress=threshold=0.03:ratio=6:attack=20:release=400[duck];"
              "[v2][duck]amix=inputs=2:duration=first:normalize=0,afade=t=out:st=%f:d=1[a]" % max(0, info['duration'] - 1))
        args += ['-filter_complex', f'[0:v]{vf}[v];{af}', '-map', '[v]', '-map', '[a]']
    else:
        args += ['-vf', vf, '-map', '0:v', '-map', '0:a?']
    os.makedirs(settings()['finished_folder'], exist_ok=True)
    out = unique(os.path.join(settings()['finished_folder'], f'{reel.name}.mp4'))
    say('Exporting 1080×1920…')
    ff(args + ['-c:v', 'libx264', '-preset', 'slow', '-crf', '18', '-maxrate', '16M', '-bufsize', '32M', '-profile:v', 'high', '-color_primaries', 'bt709',
               '-color_trc', 'bt709', '-colorspace', 'bt709', '-c:a', 'aac', '-b:a', '192k', '-ar', '48000',
               '-movflags', '+faststart', out])
    reel.done('export', final=out)
    # the finished reel's folder moves from In Progress to Done
    done_dir = os.path.join(os.path.dirname(os.path.dirname(reel.dir)), 'Done')
    if os.path.basename(os.path.dirname(reel.dir)) == 'In Progress':
        os.makedirs(done_dir, exist_ok=True)
        dest = unique(os.path.join(done_dir, os.path.basename(reel.dir)))
        shutil.move(reel.dir, dest)
        finder_tag(dest, '✓ Exported')
        say(f'Reel folder moved to: {dest}')
    say(f'✓ Finished reel: {out}')
    subprocess.run(['open', '-R', out])
