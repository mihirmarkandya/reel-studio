"""Cut an object out of a stretch of video so a caption can pass behind it.

Reads one JSON request on stdin, prints JSON lines: {"p": 0.4} for progress, then {"result": ...} or {"error": ...}.
  preview: people and main object on one frame
  frames : a mask picture per frame (people / object)
  track  : follow a hand-drawn outline (shift, stretch and lean per frame)
"""
import base64, json, math, os, shutil, struct, subprocess, sys, tempfile, zlib
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from scipy import ndimage as ndi

ROOT = os.path.dirname(os.path.abspath(__file__))
JS = os.path.join(ROOT, 'vision_cut.js')


def say(**k):
    print(json.dumps(k), flush=True)


def ff(q, *a, **k):
    return subprocess.run([q['ffmpeg'], '-nostdin', '-v', 'error', '-y', *a], check=True, capture_output=True, **k).stdout


def seek(q, f):
    return ['-ss', f'{max(0, (f - 0.5) / q["fps"]):.5f}'] if f > 0 else []


def size(q, w):
    w = min(w, q['w']) // 2 * 2
    return w, round(q['h'] * w / q['w'] / 2) * 2


def png_alpha(a):
    """A black picture whose transparency is the mask."""
    h, w = a.shape
    la = np.zeros((h, w * 2 + 1), np.uint8)
    la[:, 2::2] = a
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 4, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(la.tobytes(), 6)) + chunk(b'IEND', b''))


def vision(q, mode, files, w, h, done=lambda n: None):
    """Masks for picture files, in order. A frame where nothing is found comes back empty."""
    def some(part):
        r = subprocess.run(['osascript', '-l', 'JavaScript', JS, mode, *part], capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError('The cutout did not run (it needs macOS 14 or newer). ' + r.stderr.strip()[-200:])
        done(len(part))
    parts = [files[i:i + 8] for i in range(0, len(files), 8)]
    with ThreadPoolExecutor(2) as ex:
        list(ex.map(some, parts))
    out = []
    for f in files:
        if os.path.exists(f + '.png'):
            raw = ff(q, '-i', f + '.png', '-vf', f'scale={w}:{h}:flags=bicubic', '-f', 'rawvideo', '-pix_fmt', 'gray', '-')
            out.append(np.frombuffer(raw, np.uint8).reshape(h, w))
        else:
            out.append(np.zeros((h, w), np.uint8))
    return out


def grab(q, d, first, n, w, h):
    ff(q, *seek(q, first), '-i', q['path'], '-frames:v', str(n), '-fps_mode', 'passthrough', '-vf', f'scale={w}:{h}', '-q:v', '2', '-start_number', '0', os.path.join(d, '%05d.jpg'))
    return [os.path.join(d, f) for f in sorted(os.listdir(d)) if f.endswith('.jpg')]


def gray(q, first, n, w, h):
    raw = ff(q, *seek(q, first), '-i', q['path'], '-frames:v', str(n), '-fps_mode', 'passthrough', '-vf', f'scale={w}:{h}', '-f', 'rawvideo', '-pix_fmt', 'gray', '-')
    return np.frombuffer(raw, np.uint8).reshape(-1, h, w)


def cuts(g):
    """Frame numbers where a new shot starts."""
    s = g[:, ::16, ::16].astype(float)
    d = np.abs(np.diff(s, axis=0)).mean((1, 2))
    return {i + 1 for i, v in enumerate(d) if v > 14 and v > 4 * (np.median(d) + 0.5)}


def preview(q):
    w, h = size(q, 720)
    with tempfile.TemporaryDirectory() as d:
        src = grab(q, d, q['ref'], 1, w, h)[0]
        other = src + '.b.jpg'
        shutil.copy(src, other)
        res = {}
        for mode, f in (('people', src), ('object', other)):
            m = vision(q, mode, [f], w, h)[0]
            res[mode] = 'data:image/png;base64,' + base64.b64encode(png_alpha(m)).decode() if (m > 127).mean() > 0.001 else None
    return res


def frames(q):
    w, h = size(q, 1080)
    first, n, off = q['first'], q['last'] - q['first'] + 1, q.get('off') or []
    seen = [0]
    with tempfile.TemporaryDirectory() as d:
        files = grab(q, d, first, n, w, h)
        n = len(files)

        def done(k):
            seen[0] += k
            say(p=0.05 + 0.8 * seen[0] / n)
        ms = vision(q, q['mode'], files, w, h, done)
    newshot = cuts(gray(q, first, n, w // 4 * 2, h // 4 * 2))
    ref = min(max(q['ref'] - first, 0), n - 1)
    small = []
    for k, m in enumerate(ms):  # close pinholes
        a = m[::4, ::4] > 127
        lab, c = ndi.label(ndi.binary_fill_holes(a) & ~a)
        if c:
            tiny = np.isin(lab, 1 + np.nonzero(np.bincount(lab.ravel())[1:] < 0.0008 * a.size)[0])
            ms[k] = np.where(np.kron(ndi.binary_dilation(tiny), np.ones((4, 4), bool))[:h, :w], 255, m).astype(np.uint8)
            a = a | tiny
        small.append(a)
    keep = [None] * n

    def choose(i, prev, seen_good):
        """Which separate pieces of this frame's mask to keep, going by the frame before."""
        lab, k = ndi.label(small[i])
        if prev is None:
            drop = {lab[min(int(y * lab.shape[0]), lab.shape[0] - 1), min(int(x * lab.shape[1]), lab.shape[1] - 1)] for x, y in off} if i == ref else set()
            bad = np.isin(lab, [v for v in drop if v])
        else:
            good0, bad0 = seen_good, prev[1]
            near = lambda b: ndi.binary_dilation(b, iterations=3)
            g, b = near(good0), near(bad0)
            idx = range(1, k + 1)
            bad = np.zeros_like(small[i])
            for v, gs, bs in zip(idx, ndi.sum(g, lab, idx), ndi.sum(b, lab, idx)):
                if bs > gs or (gs == 0 and q['mode'] == 'object'):  # stay with what was chosen
                    bad |= lab == v
        return small[i] & ~bad, bad

    order = list(range(ref, n)), list(range(ref, -1, -1))
    for seq in order:
        prev, last, recent = None, None, []
        for i in seq:
            if last is not None and (max(i, last) in newshot):
                prev, recent = None, []
            keep[i] = prev = choose(i, prev, np.any(recent, 0) if recent else None)
            recent = (recent + [prev[0]])[-10:]  # a piece may blink out for a moment and come back
            last = i
    area = np.array([k[0].mean() for k in keep])
    out = os.path.join(q['out'])
    os.makedirs(out, exist_ok=True)
    starts = sorted({0, n} | newshot)
    G = np.array([k[0] for k in keep])
    up = lambda x: np.kron(x, np.ones((4, 4), x.dtype))[:h, :w]
    for i in range(n):
        a, b = max(s for s in starts if s <= i), min(s for s in starts if s > i)  # this shot only
        lo, hi = max(a, i - 4), min(b, i + 5)
        src = i
        if area[i] < 0.6 * np.median(area[lo:hi]):  # the cutout blinked: borrow the nearest good frame
            ok = [j for j in range(a, b) if area[j] >= 0.8 * np.median(area[lo:hi])]
            src = min(ok, key=lambda j: abs(j - i)) if ok else i
        m = ms[src]
        if keep[src][1].any():
            gone = np.kron(ndi.binary_dilation(keep[src][1], iterations=2), np.ones((4, 4), bool))[:h, :w]
            m = np.where(gone, 0, m)
        if q['mode'] == 'object':  # patch holes and drop blobs that only last a moment
            usual = G[max(a, i - 7):min(b, i + 8)].mean(0) > 0.5
            solid = lambda x: ndi.binary_dilation(ndi.binary_opening(x, iterations=2), iterations=3)
            hole, blob = solid(usual & ~G[src]) & usual, solid(G[src] & ~usual)
            if hole.any() or blob.any():
                m = np.where(up(blob & ~usual), 0, np.maximum(m, np.where(up(hole), 255, 0)))
                m = np.where(up(ndi.binary_dilation(hole | blob, iterations=2)), ndi.gaussian_filter(m.astype(np.float32), 3), m)
            m = m.astype(np.uint8)
        with open(os.path.join(out, f'{first + i}.png'), 'wb') as f:
            f.write(png_alpha(m))
        if i % 10 == 0:
            say(p=0.85 + 0.15 * i / n)
    if area.max() < 0.0005:
        raise RuntimeError('Nothing was found to cut out in this shot.')
    return {'from': first, 'n': n}


def track(q):
    w, h = size(q, 1080)
    s = w / q['w']
    first = q['first']
    g = gray(q, first, q['last'] - first + 1, w, h)
    n, ref = len(g), q['ref'] - first
    ref = min(max(ref, 0), n - 1)
    new = cuts(g)
    lo = max([0] + [c for c in new if c <= ref])
    hi = min([n] + [c for c in new if c > ref]) - 1
    P = np.array(q['pts'], float) * s
    # the outline as a filled shape, with a thin rim so its edge is followed too
    yy, xx = np.mgrid[0:h, 0:w]
    inside = np.zeros((h, w), bool)
    x0, y0 = np.floor(P.min(0)).astype(int).clip(0)
    x1, y1 = np.ceil(P.max(0)).astype(int) + 1
    X, Y = xx[y0:y1, x0:x1], yy[y0:y1, x0:x1]
    c = np.zeros(X.shape, bool)
    for (ax, ay), (bx, by) in zip(P, np.roll(P, -1, 0)):
        if ay != by:
            c ^= ((ay > Y) != (by > Y)) & (X < (bx - ax) * (Y - ay) / (by - ay) + ax)
    inside[y0:y1, x0:x1] = c
    if c.sum() < 60:
        raise RuntimeError('That outline is too small to follow. Draw it a little bigger.')
    ys, xs = np.nonzero(ndi.binary_dilation(inside, iterations=3))
    if len(ys) > 60000:
        pick = np.random.default_rng(0).choice(len(ys), 60000, False)
        ys, xs = ys[pick], xs[pick]
    cx, cy = P.mean(0)
    u, v = (xs - cx) / (500 * s), (ys - cy) / (500 * s)
    blurs = (8, 3, 1)
    T = {b: ndi.gaussian_filter(g[ref].astype(np.float32), b)[ys, xs].astype(float) for b in blurs}
    at = lambda a, x, y: ndi.map_coordinates(a, [y, x], order=1, mode='nearest').astype(float)

    def fit(i, p):
        for b in blurs:
            img = ndi.gaussian_filter(g[i].astype(np.float32), b)
            gy, gx = np.gradient(img)
            for _ in range(30):
                x, y = xs + p[0] + p[1] * u + p[2] * v, ys + p[3] + p[4] * u + p[5] * v
                a, c = at(gx, x, y), at(gy, x, y)
                cols = [a, a * u, a * v, c, c * u, c * v] if b < 8 else [a, 0 * a, 0 * a, c, 0 * a, 0 * a]
                J = np.stack(cols + [np.ones_like(a), T[b]], 1)
                r = at(img, x, y) - T[b]
                A = J * (1 / (1 + (r / 12) ** 2))[:, None]
                d = np.linalg.solve(A.T @ J + 1e-2 * np.eye(8), -A.T @ r)[:6]
                p = p + d
                if np.abs(d).max() < 0.02:
                    break
        return p, float(np.abs(r).mean())

    tr, err, total, seen = {ref: np.zeros(6)}, [0], hi - lo + 1, 1
    for seq in (range(ref + 1, hi + 1), range(ref - 1, lo - 1, -1)):
        p, old = np.zeros(6), np.zeros(6)
        for i in seq:
            q0 = p
            p, e = fit(i, p + 0.8 * (p - old))
            old, tr[i] = q0, p
            err.append(e)
            seen += 1
            if seen % 4 == 0:
                say(p=seen / total)
    if not all(np.isfinite(v).all() and np.abs(v).max() < 3 * w for v in tr.values()):
        raise RuntimeError('The outline lost the object. Try drawing it on a clearer frame.')
    return {'from': first + lo, 'c': [cx / s, cy / s], 'pts': q['pts'],
            'tr': [[round(float(x) / s, 3) for x in tr[i]] for i in range(lo, hi + 1)], 'loose': float(np.median(err)) > 14}


if __name__ == '__main__':
    try:
        q = json.loads(sys.stdin.read())
        say(result={'preview': preview, 'frames': frames, 'track': track}[q['do']](q))
    except subprocess.CalledProcessError as e:
        say(error='ffmpeg: ' + e.stderr.decode(errors='replace')[-300:])
    except Exception as e:
        say(error=str(e))
