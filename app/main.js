// Reel Studio window. All video work is done by the engine (../engine), run as a separate process per step.
const { app, BrowserWindow, ipcMain, dialog, shell, protocol, net } = require('electron');
const path = require('path'), fs = require('fs'), os = require('os'), crypto = require('crypto');
const { spawn, execFile, execFileSync } = require('child_process');
const { pathToFileURL } = require('url');

// Working from the repo, everything sits next to app/. In the installed app it is all inside Reel Studio.app/Contents/Resources.
const PACKED = app.isPackaged;
const REPO = PACKED ? process.resourcesPath : path.resolve(__dirname, '..');
const SUPPORT = path.join(os.homedir(), 'Library', 'Application Support', 'Reel Studio');
const PY = PACKED ? path.join(REPO, 'python', 'bin', 'python3') : path.join(REPO, '.venv', 'bin', 'python');
const ENGINE = path.join(REPO, 'engine', 'reel.py');
const CAPTION_STUDIO = PACKED ? path.join(SUPPORT, 'caption-studio') : path.join(REPO, 'caption-studio');
const THUMBS = path.join(SUPPORT, 'thumbs');
fs.mkdirSync(THUMBS, { recursive: true });
if (PACKED) installCaptionStudio();

// Caption Studio writes its projects, work files and speech model next to itself, and an app can't write inside
// itself. So the installed app copies Caption Studio (unchanged) into Application Support and points it at the
// app's own Python and ffmpeg. Your kits, added fonts, projects and the model are kept across updates.
function installCaptionStudio() {
  const src = path.join(REPO, 'caption-studio'), dst = CAPTION_STUDIO;
  const stamp = path.join(dst, '.installed'), ver = app.getVersion() + ' ' + fs.statSync(src).mtimeMs;
  if (!fs.existsSync(stamp) || fs.readFileSync(stamp, 'utf8') !== ver) {
    fs.cpSync(src, dst, { recursive: true, force: true,
      filter: s => !(path.basename(s) === 'kits.json' && fs.existsSync(path.join(dst, 'kits.json'))) });
    fs.writeFileSync(stamp, ver);
  }
  const link = (target, at) => { fs.mkdirSync(path.dirname(at), { recursive: true }); try { fs.unlinkSync(at); } catch (e) {} fs.symlinkSync(target, at); };
  link(PY, path.join(dst, '.venv', 'bin', 'python'));          // the app moves? links are remade every launch
  link(path.join(REPO, 'bin', 'ffmpeg'), path.join(dst, 'bin', 'ffmpeg'));
}

// media://file/<path>: lets the window (and the embedded Caption Studio) play local videos, with seeking
protocol.registerSchemesAsPrivileged([{ scheme: 'media', privileges: { standard: true, secure: true, supportFetchAPI: true, stream: true, corsEnabled: true, bypassCSP: true } }]);

let win, INFO = null;
const running = new Set();

// The Claude API key lives in the macOS Keychain (item "Reel Studio"), never in a file
const KC = ['-s', 'Reel Studio', '-a', 'anthropic-api-key'];
function getKey() {
  try { return execFileSync('security', ['find-generic-password', ...KC, '-w'], { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] }).trim(); }
  catch (e) { return ''; }
}
const SETTINGS = path.join(os.homedir(), 'Library', 'Application Support', 'Reel Studio', 'settings.json');

function engine(args, onLine) {
  return new Promise((resolve, reject) => {
    const env = { ...process.env, REEL_CAPTION_STUDIO: CAPTION_STUDIO }, key = getKey();
    if (PACKED) env.REEL_FFMPEG = path.join(REPO, 'bin', 'ffmpeg');
    if (key) env.ANTHROPIC_API_KEY = key;   // the key you saved in Settings wins
    const p = spawn(PY, [ENGINE, ...args], { cwd: REPO, env });
    running.add(p);
    let json = null, err = '', buf = '';
    p.stdout.on('data', d => {
      buf += d; const lines = buf.split('\n'); buf = lines.pop();
      for (const l of lines) {
        if (l.startsWith('@@JSON ')) json = JSON.parse(l.slice(7));
        else if (l.trim() && onLine) onLine(l);
      }
    });
    p.stderr.on('data', d => { err += d; });
    p.on('close', code => {
      running.delete(p);
      if (buf.startsWith('@@JSON ')) json = JSON.parse(buf.slice(7)); else if (buf.trim() && onLine) onLine(buf);
      if (code === 0) resolve(json);
      else reject(new Error((err.match(/✗ (.*)/s) || [, err.trim().split('\n').slice(-3).join('\n') || 'Something went wrong'])[1].trim()));
    });
  });
}

ipcMain.handle('engine', async (e, args) => {
  const id = crypto.randomUUID();
  try { return { ok: true, data: await engine(args, line => win?.webContents.send('log', line)) }; }
  catch (err) { return { ok: false, error: err.message }; }
});

ipcMain.handle('info', async () => { INFO = INFO || await engine(['info']); return { ...INFO, has_key: !!getKey() || !!process.env.ANTHROPIC_API_KEY, key_saved: !!getKey() }; });

// The labelling prompt, with this Mac's folder and this app's own tool paths filled in, copied for pasting into Claude
ipcMain.handle('labelPrompt', (e, folder) => {
  const tpl = fs.readFileSync(path.join(REPO, 'labeller', 'PROMPT.md'), 'utf8');
  const reel = `"${PY}" "${ENGINE}"`;
  require('electron').clipboard.writeText(tpl.split('{{REEL}}').join(reel).split('{{FOLDER}}').join(folder));
  return true;
});
// Delete a reel = move its folder to the Trash (recoverable). Only folders inside the reels folder; footage is never touched.
ipcMain.handle('trashReel', async (e, dir) => {
  if (!INFO) INFO = await engine(['info']);
  const root = fs.realpathSync(INFO.settings.reels_folder), target = fs.realpathSync(dir);
  if (!target.startsWith(root + path.sep) || !fs.existsSync(path.join(target, 'project.json'))) return { error: 'That is not one of your reels.' };
  await shell.trashItem(target);
  return { ok: true };
});
ipcMain.handle('key:save', async (e, key) => {
  key = String(key || '').trim();
  if (!key) { try { execFileSync('security', ['delete-generic-password', ...KC], { stdio: 'ignore' }); } catch (err) {} return { saved: false }; }
  if (!/^sk-ant-[A-Za-z0-9_-]{20,}$/.test(key)) return { error: 'That does not look like a Claude API key (it starts with sk-ant-).' };
  execFileSync('security', ['add-generic-password', ...KC, '-l', 'Reel Studio: Claude API key', '-U', '-w', key], { stdio: 'ignore' });
  return { saved: true };
});
ipcMain.handle('key:test', async () => {
  try { await engine(['checkkey']); return { ok: true }; } catch (err) { return { ok: false, error: err.message }; }
});
ipcMain.handle('settings:get', () => JSON.parse(fs.readFileSync(SETTINGS, 'utf8')));
ipcMain.handle('settings:set', (e, s) => {
  const cur = JSON.parse(fs.readFileSync(SETTINGS, 'utf8'));
  fs.writeFileSync(SETTINGS, JSON.stringify({ ...cur, ...s }, null, 1)); INFO = null; return true;
});

ipcMain.handle('pick', async (e, { kind, title, filters, defaultPath }) => {
  const r = await dialog.showOpenDialog(win, { title, defaultPath, properties: [kind === 'folder' ? 'openDirectory' : 'openFile'], filters });
  return r.canceled ? null : r.filePaths[0];
});

ipcMain.handle('writeTemp', (e, text) => {
  const f = path.join(os.tmpdir(), `reelstudio-${Date.now()}.txt`); fs.writeFileSync(f, text, 'utf8'); return f;
});
ipcMain.handle('reveal', (e, p) => shell.showItemInFolder(p));
ipcMain.handle('exists', (e, p) => fs.existsSync(p));
ipcMain.handle('listdir', (e, p) => fs.existsSync(p) ? fs.readdirSync(p).filter(f => !f.startsWith('.')).map(f => ({ f, t: fs.statSync(path.join(p, f)).mtimeMs })) : []);

// a small picture from a clip at a given second, made once and kept
const thumbQ = []; let thumbRunning = 0;
ipcMain.handle('thumb', async (e, file, t) => {
  if (!INFO) INFO = await engine(['info']);
  const key = crypto.createHash('md5').update(`${file}@${(+t).toFixed(2)}`).digest('hex');
  const out = path.join(THUMBS, key + '.jpg');
  if (fs.existsSync(out)) return out;
  await new Promise(res => { thumbQ.push(res); pump(); });
  try {
    await new Promise((res, rej) => execFile(INFO.ffmpeg, ['-loglevel', 'error', '-y', '-ss', String(t), '-i', file, '-frames:v', '1',
      '-vf', 'scale=270:480:force_original_aspect_ratio=increase,crop=270:480', '-q:v', '4', out], err => err ? rej(err) : res()));
  } catch (err) { return null; }
  finally { thumbRunning--; pump(); }
  return out;
});
// a strip of frames across the whole clip, for scrubbing in the clip picker (each frame found by its own fast seek)
const STRIP_N = 12;
function clipSeconds(file) {
  return new Promise(res => execFile(INFO.ffmpeg, ['-hide_banner', '-i', file], (err, so, se) => {
    const m = /Duration: (\d+):(\d+):([\d.]+)/.exec(se || ''); res(m ? +m[1] * 3600 + +m[2] * 60 + +m[3] : 0); }));
}
ipcMain.handle('strip', async (e, file, seconds) => {
  if (!INFO) INFO = await engine(['info']);
  const key = crypto.createHash('md5').update('strip2:' + file).digest('hex');
  const out = path.join(THUMBS, key + '.jpg'), meta = out + '.json';
  if (fs.existsSync(out) && fs.existsSync(meta)) return { path: out, ...JSON.parse(fs.readFileSync(meta, 'utf8')) };
  const dur = (await clipSeconds(file)) || +seconds || 0;
  if (!dur) return null;
  const times = Array.from({ length: STRIP_N }, (_, k) => +((dur * (k + 0.5)) / STRIP_N).toFixed(2));
  const args = ['-loglevel', 'error', '-y'];
  times.forEach(t => args.push('-ss', String(t), '-i', file));
  const fc = times.map((_, k) => `[${k}:v]scale=135:240:force_original_aspect_ratio=increase,crop=135:240,setsar=1,trim=end_frame=1[f${k}]`).join(';')
    + ';' + times.map((_, k) => `[f${k}]`).join('') + `hstack=inputs=${STRIP_N}`;
  await new Promise(res => { thumbQ.push(res); pump(); });
  try {
    await new Promise((res, rej) => execFile(INFO.ffmpeg, [...args, '-filter_complex', fc, '-frames:v', '1', '-q:v', '5', out], err => err ? rej(err) : res()));
  } catch (err) { return null; }
  finally { thumbRunning--; pump(); }
  fs.writeFileSync(meta, JSON.stringify({ times, seconds: dur }));
  return { path: out, times, seconds: dur };
});

function pump() { while (thumbRunning < 4 && thumbQ.length) { thumbRunning++; thumbQ.shift()(); } }

// Caption Studio runs as its own little server, told where this reel's finished videos go
let cs = null;
ipcMain.handle('captionStudio', async (e, outDir) => {
  if (!INFO) INFO = await engine(['info']);
  const port = INFO.settings.caption_port;
  if (cs && cs.outDir === outDir && cs.proc.exitCode === null) return `http://localhost:${port}/`;
  if (cs) { cs.proc.kill(); await new Promise(r => setTimeout(r, 400)); }
  fs.mkdirSync(outDir, { recursive: true });
  const proc = spawn(PY, [path.join(CAPTION_STUDIO, 'server.py')], {
    cwd: CAPTION_STUDIO, env: { ...process.env, CAPTION_STUDIO_OUT: outDir, CAPTION_STUDIO_PORT: String(port), BROWSER: 'true' } });
  cs = { proc, outDir };
  let log = ''; proc.stdout.on('data', d => log += d); proc.stderr.on('data', d => log += d);
  for (let i = 0; i < 60; i++) {
    await new Promise(r => setTimeout(r, 250));
    const m = log.match(/localhost:(\d+)/);
    try { const u = `http://localhost:${m ? m[1] : port}/`; const r = await net.fetch(u + 'api/kits'); if (r.ok) return u; } catch (err) {}
    if (proc.exitCode !== null) break;
  }
  throw new Error('Caption Studio did not start: ' + log.slice(-400));
});

function createWindow() {
  win = new BrowserWindow({
    width: 1440, height: 900, minWidth: 1100, minHeight: 700, title: 'Reel Studio', backgroundColor: '#141416',
    titleBarStyle: 'hiddenInset',
    webPreferences: { preload: path.join(__dirname, 'preload.js'), webviewTag: true, contextIsolation: true, sandbox: false },
  });
  win.loadFile(path.join(__dirname, 'ui', 'index.html'));
}

app.whenReady().then(() => {
  // serves local files with byte ranges, so videos can seek
  const TYPES = { '.mp4': 'video/mp4', '.m4v': 'video/mp4', '.mov': 'video/quicktime', '.jpg': 'image/jpeg', '.png': 'image/png',
    '.wav': 'audio/wav', '.mp3': 'audio/mpeg', '.m4a': 'audio/mp4', '.aac': 'audio/aac' };
  const { Readable } = require('stream');
  protocol.handle('media', req => {
    const p = decodeURIComponent(new URL(req.url).pathname);
    let size; try { size = fs.statSync(p).size; } catch (e) { return new Response('not found', { status: 404 }); }
    const headers = { 'Content-Type': TYPES[path.extname(p).toLowerCase()] || 'application/octet-stream',
      'Accept-Ranges': 'bytes', 'Access-Control-Allow-Origin': '*' };
    const m = /bytes=(\d*)-(\d*)/.exec(req.headers.get('range') || '');
    if (!m) return new Response(Readable.toWeb(fs.createReadStream(p)), { status: 200, headers: { ...headers, 'Content-Length': String(size) } });
    let start = m[1] ? +m[1] : size - +m[2], end = m[1] && m[2] ? Math.min(+m[2], size - 1) : size - 1;
    if (start >= size) return new Response(null, { status: 416, headers: { ...headers, 'Content-Range': `bytes */${size}` } });
    return new Response(Readable.toWeb(fs.createReadStream(p, { start, end })), { status: 206,
      headers: { ...headers, 'Content-Length': String(end - start + 1), 'Content-Range': `bytes ${start}-${end}/${size}` } });
  });
  createWindow();
});
app.on('window-all-closed', () => app.quit());
app.on('before-quit', () => { if (cs) cs.proc.kill(); for (const p of running) p.kill(); });
