// Reel Studio screens. Every change goes through the engine, which keeps project.json up to date.
const $ = s => document.querySelector(s);
const h = (tag, attrs = {}, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k === 'class') e.className = v;
    else if (v !== false && v != null) e.setAttribute(k, v === true ? '' : v);
  }
  for (const k of kids.flat()) if (k != null && k !== false) e.append(k.nodeType ? k : document.createTextNode(k));
  return e;
};
const STEPS = [['script', 'Script'], ['shots', 'Shots'], ['voice', 'Voice'], ['roughcut', 'Rough cut'], ['stabilise', 'Stabilise'],
  ['colour', 'Colour'], ['captions', 'Captions & art'], ['music', 'Music'], ['export', 'Export']];
const LOOKS = ['natural', 'warm', 'cool', 'punchy', 'soft film'];
const S = { info: null, reels: [], dir: null, p: null, step: 'script', clips: null, openChat: null, sel: null };
const base = f => f.split('/').pop();
const rp = rel => S.dir + '/' + rel;

// ---------- engine runs, with a small log window
let logLines = [];
rs.onLog(l => { logLines.push(l); $('#logBody').textContent = logLines.slice(-200).join('\n'); $('#logBody').scrollTop = 1e9; });
$('#logClose').onclick = () => $('#log').hidden = true;
async function run(args, title, { quiet = false } = {}) {
  logLines = [];
  if (!quiet) { $('#log').hidden = false; $('#log').classList.remove('err'); $('#logTitle').textContent = title + '…'; $('#logBody').textContent = ''; }
  document.body.style.cursor = 'progress';
  const r = await rs.engine(args);
  document.body.style.cursor = '';
  if (!r.ok) {
    $('#log').hidden = false; $('#log').classList.add('err'); $('#logTitle').textContent = 'Could not finish: ' + title;
    $('#logBody').textContent = [...logLines, '', r.error].join('\n');
    throw new Error(r.error);
  }
  if (!quiet) { $('#logTitle').textContent = '✓ ' + title; setTimeout(() => { if ($('#logTitle').textContent === '✓ ' + title) $('#log').hidden = true; }, 2500); }
  return r.data;
}

// ---------- home
async function home() {
  S.dir = null; $('#home').hidden = false; $('#reel').hidden = true; $('#backBtn').hidden = true; $('#newBtn').hidden = false;
  $('#title').textContent = 'Reel Studio'; $('#sub').textContent = '';
  S.reels = (await run(['list'], 'Loading', { quiet: true })).reels;
  for (const [id, group] of [['#inprog', 'In Progress'], ['#done', 'Done']]) {
    const box = $(id); box.replaceChildren();
    const list = S.reels.filter(r => r.group === group);
    if (!list.length) box.append(h('div', { class: 'empty' }, group === 'Done' ? 'Finished reels appear here.' : 'No reels yet. Press New reel.'));
    for (const r of list) {
      const last = [...STEPS].reverse().find(([k]) => r.steps[k]);
      const del = h('button', { class: 'cardx', title: 'Move this reel to the Trash', onclick: async e => {
        e.stopPropagation();
        if (!confirm(`Move "${r.name}" to the Trash?\n\nYour footage is not touched. You can get the reel back from the Trash.`)) return;
        const res = await rs.trashReel(r.dir); if (res.error) return alert(res.error); home();
      } }, '✕');
      box.append(h('div', { class: 'card', onclick: () => open(r.dir) }, del, h('b', {}, r.name),
        h('div', { class: 'muted' }, `${r.lines} lines · ${r.updated || ''}`), h('div', { style: 'margin-top:8px' },
          h('span', { class: 'chip' + (last ? ' ok' : '') }, last ? '✓ ' + last[1] : 'Just started'))));
    }
  }
}
$('#backBtn').onclick = () => home();

// ---------- new reel
$('#newBtn').onclick = async () => {
  S.info = S.info || await rs.info();
  const log = S.info.settings.shot_log;
  if (!$('#nFootage').value && log) $('#nFootage').value = log.replace(/\/[^/]+$/, '');
  $('#newDlg').showModal(); logStatus();
};
// show how the pasted script will be cut into shots, before anything is made
let splitTimer;
async function splitPreview(text, countEl, listEl, boxEl) {
  const lines = (await splitLines(text));
  boxEl.hidden = !lines.length; countEl.textContent = `${lines.length} shot${lines.length === 1 ? '' : 's'}`;
  if (listEl) listEl.replaceChildren(...lines.map(l => h('li', {}, l)));
  return lines;
}
async function splitLines(text) {
  if (!text.trim()) return [];
  const r = await rs.engine(['splitscript', await rs.writeTemp(text)]);
  return r.ok ? r.data.lines : [];
}
$('#nScript').oninput = () => { clearTimeout(splitTimer); splitTimer = setTimeout(() => splitPreview($('#nScript').value, $('#nSplitCount'), $('#nSplitList'), $('#nSplit')), 400); };
// does this footage folder have a Shot_Log.csv with a description for each clip?
async function logStatus() {
  const folder = $('#nFootage').value, box = $('#nLog');
  box.hidden = !folder; if (!folder) return;
  $('#nLogText').textContent = 'Checking your clips…';
  const r = await rs.engine(['label', 'check', folder]);
  if (!r.ok) { $('#nLogText').textContent = r.error; return; }
  const c = r.data;
  $('#nCopy').style.display = c.missing ? '' : 'none';
  $('#nLogText').textContent = !c.clips ? 'No video clips found in this folder.'
    : !c.missing ? `✓ All ${c.clips} clips are described.`
    : !c.described ? `${c.clips} clips, none described yet: the Shot assistant would only see file names. Label them first: copy the prompt and paste it into Claude.`
    : `${c.described} of ${c.clips} clips are described. Label the rest for better shot picks.`;
}
$('#nCopy').onclick = async () => { await rs.labelPrompt($('#nFootage').value); $('#nLogText').textContent = 'Copied. Paste it into Claude (Claude Code, or the Claude app with access to this folder). When it is done, come back and press Choose… again to re-check.'; };
$('#nPick').onclick = async () => { const f = await rs.pick({ kind: 'folder', title: 'Footage folder' }); if (f) { $('#nFootage').value = f; logStatus(); } };
$('#newDlg').addEventListener('close', async () => {
  if ($('#newDlg').returnValue !== 'ok') return;
  const name = $('#nName').value.trim(), footage = $('#nFootage').value, script = $('#nScript').value;
  const owner = $('#nOwner').value;
  if (!name || !footage || !script.trim() || !owner) return alert('A reel needs a name, whose reel it is, a footage folder and a script.');
  const f = await rs.writeTemp(script);
  await run(['new', name, '--script', f, '--footage', footage, ...(owner === 'Anyone' ? [] : ['--owner', owner])], 'Creating ' + name);
  const r = (await run(['list'], 'Loading', { quiet: true })).reels.find(x => x.group === 'In Progress' && x.name.toLowerCase() === name.replace(/[^A-Za-z0-9 _-]+/g, '').trim().toLowerCase());
  $('#nName').value = ''; $('#nScript').value = ''; $('#nOwner').value = ''; $('#nSplit').hidden = true;
  if (r) open(r.dir, 'shots'); else home();
});

// ---------- one reel
async function open(dir, step) {
  S.dir = dir; S.clips = null; S.openChat = null; S.sel = null;
  await reload();
  $('#home').hidden = true; $('#reel').hidden = false; $('#backBtn').hidden = false; $('#newBtn').hidden = true;
  const next = STEPS.find(([k]) => !S.p.steps[k]);
  show(step || (next ? next[0] : 'export'));
}
async function reload() {
  const d = await run(['show', S.dir], 'Loading', { quiet: true });
  S.p = d.project; S.dir = d.dir;
  $('#title').textContent = S.p.name; $('#sub').textContent = S.dir.includes('/Done/') ? 'Done' : 'In progress';
  renderSteps();
}
function renderSteps() {
  $('#steps').replaceChildren(...STEPS.map(([k, label], i) => h('div', {
    class: 'step' + (S.p.steps[k] ? ' done' : '') + (S.step === k ? ' on' : ''), onclick: () => show(k),
  }, h('span', { class: 'dot' }, S.p.steps[k] ? '✓' : String(i + 1)), label)));
}
function show(step) {
  S.step = step; renderSteps();
  $('#reel').classList.toggle('wide', step === 'captions');
  const panel = $('#panel'); panel.replaceChildren(); panel.scrollTop = 0;
  ({ script, shots, voice, roughcut, stabilise, colour, captions, music, export: exportStep })[step](panel);
}
async function redo(args, title, step) { try { await run(args, title); } finally { await reload(); show(step || S.step); } }

// preview: any file, optionally from a second
function preview(path, label, t = 0) {
  const v = $('#vid');
  if (!path) { v.removeAttribute('src'); v.load(); $('#novid').hidden = false; $('#vidLabel').textContent = ''; return; }
  $('#novid').hidden = true; $('#vidLabel').textContent = label || '';
  const src = rs.media(path);
  if (v.getAttribute('src') !== src) { v.src = src; v.addEventListener('loadedmetadata', () => { v.currentTime = t; }, { once: true }); }
  else v.currentTime = t;
}
const out = k => S.p.outputs && S.p.outputs[k] ? rp(S.p.outputs[k]) : null;
const latestCut = () => out('final') || out('captions') || out('colour') || out('stabilised') || out('roughcut');
function showLatest() { const f = latestCut(); preview(f, f ? base(f) : ''); }
const head = (title, lead) => [h('h3', {}, title), h('p', { class: 'lead' }, lead)];

// ---------- script
function script(panel) {
  const ta = h('textarea', { rows: 18 }); ta.value = S.p.lines.join('\n');
  const note = h('span', { class: 'dirty' }), count = h('span', { class: 'muted' });
  const refresh = () => { const lines = ta.value.split('\n').filter(l => l.trim()), w = ta.value.split(/\s+/).filter(Boolean).length;
    count.textContent = `${lines.length} shot${lines.length === 1 ? '' : 's'}` + (lines.length < 3 && w > 25 ? ' · this looks like one block: press "Split into shots"' : ''); };
  refresh();
  ta.oninput = () => { note.textContent = 'Not saved'; refresh(); };
  panel.append(...head('Script', 'One line per shot. A line in [brackets] is a picture-only shot, e.g. [end: dusk from the car]. Saving keeps each line\'s shot and re-times the voice.'),
    ta, h('div', { class: 'bar', style: 'margin-top:12px' },
      h('button', { class: 'primary', onclick: async () => { await redo(['script', S.dir, '--file', await rs.writeTemp(ta.value)], 'Saving the script'); } }, 'Save script'),
      h('button', { onclick: async () => { const l = await splitLines(ta.value); if (l.length) { ta.value = l.join('\n'); refresh(); note.textContent = 'Not saved'; } } }, 'Split into shots'), note, count));
  showLatest();
}

// ---------- shots
async function clips() { if (!S.clips) S.clips = (await run(['footage', S.dir], 'Reading footage', { quiet: true })).clips; return S.clips; }
function thumbImg(file, t) {
  const img = h('img', { alt: '' });
  rs.thumb(file.startsWith('/') ? file : S.p.footage + '/' + file, t || 0).then(p => { if (p) img.src = rs.media(p); });
  return img;
}
function shots(panel) {
  panel.append(...head('Shots', 'One clip per line. Click a shot to see it on the right. Not right? Change the clip, move the start, or tell the Shot assistant why and pick from its three ideas.'));
  const who = h('select', { onchange: async () => { await redo(['owner', S.dir, who.value], 'Saving whose reel this is'); S.clips = null; } },
    ...[['Mihir', 'Mihir'], ['Aparika', 'Aparika'], ['', 'Anyone']].map(([v, t]) => h('option', { value: v || 'anyone', selected: (S.p.owner || '') === v }, t)));
  panel.append(h('div', { class: 'bar' }, h('label', { class: 'muted', style: 'display:flex;gap:6px;align-items:center' }, 'Whose reel', who),
    h('button', { disabled: !(S.info && S.info.has_key), title: 'Add your Claude API key in Settings', onclick: async () => {
      const n = S.p.lines.length, words = S.p.lines.join(' ').split(/\s+/).length;
      if (n < 3 && words > 25) return alert('Your script is only ' + n + ' line' + (n === 1 ? '' : 's') + ' long, so Claude would pick just that many clips. Open Script and press "Split into shots" first.');
      if (!confirm(`Claude will pick a clip for each of the ${n} lines` + (S.p.owner ? `, leaving out clips with ${S.p.owner === 'Mihir' ? 'Aparika' : 'Mihir'}` : '') + '. This uses your Claude API key and costs about 10 to 20 cents. Your current picks are replaced. Go ahead?')) return;
      await redo(['shots', S.dir, '--auto'], 'Claude is picking shots');
    } }, 'Let Claude pick all'),
    h('button', { onclick: async () => { const f = await rs.pick({ title: 'Shot picks (text)', filters: [{ name: 'Text', extensions: ['txt'] }] }); if (f) await redo(['shots', S.dir, '--picks', f], 'Reading picks'); } }, 'Import picks…'),
    S.p.steps.shots && !S.p.steps.roughcut ? h('span', { class: 'dirty' }, 'Shots changed: remake the rough cut to see them in the video.') : null));
  if (!S.p.shots.length) { panel.append(h('p', { class: 'muted' }, 'No shots yet. Let Claude pick, import your picks, or choose a clip for each line below.')); }
  S.p.lines.forEach((line, i) => panel.append(shotRow(line, i)));
  showLatest();
}
function shotRow(line, i) {
  const s = S.p.shots[i];
  const set = (args, title) => redo(['shots', S.dir, '--set', String(i + 1), ...args], title || `Line ${i + 1}`);
  const row = h('div', { class: 'shot' + (S.sel === i ? ' sel' : '') });
  const inp = h('input', { type: 'number', step: '0.1', min: '0', value: s ? s.in : 0, title: 'Start (seconds into the clip)' });
  inp.onchange = () => set(['--in', inp.value], `Line ${i + 1}: start at ${inp.value}s`);
  const stab = h('input', { type: 'checkbox' }); stab.checked = !!(s && s.stabilise);
  stab.onchange = () => set([stab.checked ? '--stabilise' : '--no-stabilise']);
  const body = h('div', {},
    h('div', { class: 'line' }, line),
    h('div', { class: 'file' }, s ? s.file + (s.why ? ` · ${s.why}` : '') : 'No clip yet'),
    h('div', { class: 'ctl' },
      h('button', { class: 'small', onclick: e => { e.stopPropagation(); chooseClip(i); } }, s ? 'Change clip' : 'Choose clip'),
      s ? h('span', { class: 'muted' }, 'start') : null, s ? inp : null, s ? h('span', { class: 'muted' }, 's') : null,
      s ? h('label', { class: 'chk' }, stab, 'Stabilise') : null,
      h('button', { class: 'small', onclick: e => { e.stopPropagation(); S.openChat = S.openChat === i ? null : i; show('shots'); } },
        S.openChat === i ? 'Close assistant' : 'Shot assistant')));
  if (S.openChat === i) body.append(chat(i, set));
  row.append(h('div', { class: 'n' }, String(i + 1)), s ? thumbImg(s.file, s.in) : h('img'), body);
  row.onclick = e => {
    if (e.target.closest('input,button,textarea,.chat')) return;
    S.sel = i; document.querySelectorAll('.shot').forEach((r, k) => r.classList.toggle('sel', k === i));
    if (s) preview(S.p.footage + '/' + s.file, `Line ${i + 1}: ${s.file} from ${s.in}s`, s.in);
  };
  return row;
}
function chat(i, set) {
  const hist = (S.p.assistant || {})[String(i)] || [];
  const box = h('div', { class: 'chat' });
  const optCards = opts => h('div', { class: 'opts' }, opts.map(o => h('div', { class: 'opt' }, thumbImg(o.file, o.in),
    h('div', {}, o.why), h('div', { class: 'muted' }, `${base(o.file).slice(0, 40)} @${o.in}s`),
    h('button', { class: 'small', onclick: () => preview(S.p.footage + '/' + o.file, `${o.file} from ${o.in}s`, o.in) }, 'Preview'),
    h('button', { class: 'small primary', onclick: () => set(['--clip', o.file, '--in', String(o.in)], `Line ${i + 1}: new clip`) }, 'Use this'))));
  for (const m of hist) box.append(h('div', { class: 'msg me' }, m.note), h('div', { class: 'msg' }, m.reply), optCards(m.options));
  const ta = h('textarea', { rows: 2, placeholder: 'Why isn\'t this shot working? e.g. "this doesn\'t feel like starting a business"' });
  const send = h('button', { class: 'primary small', onclick: async () => {
    if (!ta.value.trim()) return;
    send.disabled = true; send.textContent = 'Thinking…';
    try { const r = await run(['suggest', S.dir, '--line', String(i + 1), '--note', ta.value.trim()], 'Shot assistant');
      await reload(); show('shots'); $('#vidLabel').textContent = `Shot assistant: this question cost about ${Math.max(1, Math.round(r.cost * 100))}¢`;
    } catch (e) { send.disabled = false; send.textContent = 'Ask'; }
  } }, 'Ask');
  if (!(S.info && S.info.has_key)) { send.disabled = true; ta.disabled = true; ta.placeholder = 'Add your Claude API key in Settings to use the Shot assistant.'; }
  box.append(h('div', { class: 'row', style: 'align-items:flex-end' }, ta, send),
    h('div', { class: 'muted', style: 'font-size:12px;margin-top:4px' }, 'Uses your Claude API key: about 8 cents for the first question, then about 2 cents each if you ask again within 5 minutes.'));
  return box;
}
async function chooseClip(i) {
  const list = await clips();
  $('#clipTitle').textContent = `Clip for line ${i + 1}`;
  const grid = $('#clipGrid'), search = $('#clipSearch'), all = $('#clipAll'); search.value = ''; all.checked = false;
  const nEx = list.filter(c => c.excluded).length, other = S.p.owner === 'Mihir' ? 'Aparika' : 'Mihir';
  $('#clipAllLbl').hidden = !nEx; $('#clipAllTxt').textContent = `Also show ${nEx} clips with ${other}`; all.onchange = () => draw();
  const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { io.unobserve(e.target); const c = e.target.__clip;
    rs.thumb(S.p.footage + '/' + c.file, Math.min(1, (+c.seconds || 2) / 3)).then(p => { if (p) e.target.querySelector('img').src = rs.media(p); }); } }), { root: grid });
  const draw = () => {
    const q = search.value.toLowerCase().split(/\s+/).filter(Boolean);
    grid.replaceChildren();
    for (const c of list.filter(c => (all.checked || !c.excluded) && q.every(w => (c.file + ' ' + c.about + ' ' + c.tags + ' ' + c.people).toLowerCase().includes(w))).slice(0, 1000)) {
      const el = h('div', { class: 'clip', title: c.about, onclick: async () => { $('#clipDlg').close();
          await redo(['shots', S.dir, '--set', String(i + 1), '--clip', c.file, '--in', String(el.__t || 0)], `Line ${i + 1}: new clip from ${el.__t || 0}s`); } },
        h('div', { class: 'scrub' }, h('img', { alt: '' }), h('div', { class: 'film' }), h('div', { class: 'track' }, h('div', { class: 'knob' })), h('span', { class: 'when' })),
        h('div', {}, c.about.slice(0, 60)));
      el.__clip = c; grid.append(el); io.observe(el); scrubber(el, c);
    }
  };
  search.oninput = draw; draw(); $('#clipDlg').showModal(); search.focus();
}
// slide the mouse across a clip to see through it; clicking uses the moment you are on
function scrubber(el, c) {
  const box = el.querySelector('.scrub'), film = box.querySelector('.film'), knob = box.querySelector('.knob'), when = box.querySelector('.when');
  let strip = null, asked = false;
  box.onmouseenter = async () => {
    box.classList.add('on');
    if (asked) return; asked = true; box.classList.add('loading');
    strip = await rs.strip(S.p.footage + '/' + c.file, c.seconds);
    box.classList.remove('loading');
    if (strip) { film.style.backgroundImage = `url("${rs.media(strip.path)}")`; film.style.backgroundSize = `${strip.times.length * 100}% 100%`; box.classList.add('ready'); }
  };
  box.onmousemove = e => {
    const r = box.getBoundingClientRect(), x = Math.min(0.999, Math.max(0, (e.clientX - r.left) / r.width));
    knob.style.left = (x * 100) + '%';
    if (!strip) return;
    const n = strip.times.length, k = Math.floor(x * n);
    film.style.backgroundPosition = `${(k / (n - 1)) * 100}% 0`;
    el.__t = strip.times[k]; when.textContent = `${strip.times[k].toFixed(1)}s / ${strip.seconds.toFixed(1)}s`;
  };
  box.onmouseleave = () => { box.classList.remove('on'); };
}
$('#clipClose').onclick = () => $('#clipDlg').close();

// ---------- voice
function voice(panel) {
  const v = S.p.voice;
  panel.append(...head('Voice', 'Bring in a recorded voiceover, or make it in your own voice. Then each script line is timed to when it is said.'));
  panel.append(h('div', { class: 'bar' },
    h('button', { class: 'primary', onclick: async () => { const f = await rs.pick({ title: 'Voiceover', filters: [{ name: 'Audio', extensions: ['wav', 'mp3', 'm4a', 'aac', 'aif', 'aiff', 'mp4', 'mov'] }] }); if (f) await redo(['voice', S.dir, '--file', f], 'Bringing in the voice'); } }, 'Choose recording…'),
    h('button', { disabled: !(S.info && S.info.settings.voice_python), title: 'Needs your voice sample in Settings', onclick: () => redo(['voice', S.dir, '--clone'], 'Making the voice') }, 'Make it in my voice')));
  if (!v) return showLatest();
  panel.append(h('p', {}, `${v.how === 'clone' ? 'Made in your voice' : 'Recording: ' + (v.from || '')} · ${v.seconds || ''}s`),
    h('audio', { controls: true, src: rs.media(rp(v.file)), style: 'width:100%;margin-bottom:14px' }),
    h('div', { class: 'lines' }, S.p.timing.map(t => h('div', {}, `${t.start.toFixed(2)}s   ${S.p.lines[t.line]}`))));
  showLatest();
}

// ---------- cut steps
function stepPanel(panel, title, lead, label, args, outKey, extra) {
  panel.append(...head(title, lead));
  if (extra) panel.append(extra);
  panel.append(h('div', { class: 'bar' }, h('button', { class: 'primary', onclick: () => redo(args, title) }, label),
    out(outKey) && S.p.steps[outKey === 'stabilised' ? 'stabilise' : outKey] ? h('button', { onclick: () => rs.reveal(out(outKey)) }, 'Show in Finder') : null));
  const f = out(outKey); preview(f && S.p.steps[outKey === 'stabilised' ? 'stabilise' : outKey] ? f : latestCut(), f ? base(f) : '');
}
const roughcut = p => stepPanel(p, 'Rough cut', 'Puts every shot on the voice, from the original clips (they are never changed). 1080×1920, 30 fps.', 'Make rough cut', ['roughcut', S.dir], 'roughcut');
const stabilise = p => {
  const marked = S.p.shots.filter(s => s.stabilise).map(s => s.line + 1);
  stepPanel(p, 'Stabilise', marked.length ? `Steadies the shots marked in Shots: lines ${marked.join(', ')}.` : 'No shots are marked. Tick "Stabilise" on shaky shots in Shots, or go on: the cut stays as it is.',
    'Stabilise', ['stabilise', S.dir], 'stabilised');
};
function colour(panel) {
  let look = (S.p.colour || {}).look || 'natural';
  const row = h('div', { class: 'looks', style: 'margin-bottom:18px' }, LOOKS.map(l => h('button', { class: l === look ? 'on' : '', onclick: e => {
    look = l; row.querySelectorAll('button').forEach(b => b.classList.toggle('on', b.textContent === l)); } }, l)));
  stepPanel(panel, 'Colour', 'A gentle look over the whole reel. iPhone HDR is already turned into normal colour so it looks the same everywhere.', 'Apply look',
    ['colour', S.dir], 'colour', row);
  panel.querySelector('.bar button.primary').onclick = () => redo(['colour', S.dir, '--look', look], 'Colour: ' + look);
}

// ---------- captions: Caption Studio itself, with this reel's video already in it
async function captions(panel) {
  if (!S.p.steps.colour) { panel.append(...head('Captions & art', 'Finish Colour first.')); return; }
  const fin = S.dir + '/captions/finished';
  const done = (await rs.listdir(fin)).filter(x => x.f.endsWith('.mp4')).sort((a, b) => b.t - a.t);
  panel.append(h('div', { class: 'bar' }, h('h3', { style: 'margin:0' }, 'Captions & art'),
    h('span', { class: 'muted' }, 'Your Caption Studio, unchanged. The video and script are loaded: press Auto-caption, style, then Export MP4.'),
    h('div', { class: 'grow' }),
    done.length ? h('span', { class: 'chip ok' }, '✓ ' + done[0].f) : h('span', { class: 'chip' }, 'Not exported yet'),
    h('button', { onclick: () => show('export') }, 'Next: Export →')));
  let url;
  try { url = await rs.captionStudio(fin); } catch (e) { panel.append(h('p', { class: 'muted' }, e.message)); return; }
  const wv = h('webview', { src: url });
  panel.append(wv);
  const video = rs.media(out('colour')), name = S.p.name + '.mp4', lines = S.p.lines.filter(l => !/^\[.*\]$/.test(l)).join('\n');
  wv.addEventListener('did-finish-load', () => wv.executeJavaScript(`(async () => {
    const b = await (await fetch(${JSON.stringify(video)})).blob();
    const f = new File([b], ${JSON.stringify(name)}, {type: 'video/mp4'});
    const dt = new DataTransfer(); dt.items.add(f);
    document.querySelector('#stage').dispatchEvent(new DragEvent('drop', {dataTransfer: dt, bubbles: true, cancelable: true}));
    const s = document.querySelector('#acScript'); if (s && !s.value) s.value = ${JSON.stringify(lines)};
    return 'ok';
  })()`).catch(e => console.error(e)), { once: true });
}

// ---------- music
function music(panel) {
  const m = S.p.music;
  const vol = h('input', { type: 'range', min: '0.05', max: '0.8', step: '0.05', value: m ? m.volume : 0.25 });
  const start = h('input', { type: 'number', min: '0', step: '0.5', value: m ? m.start : 0, style: 'width:90px' });
  panel.append(...head('Music', 'Optional. Bring a song you have the right to use; it dips under your voice and fades at the end.'),
    m ? h('p', {}, '♪ ' + base(m.file)) : h('p', { class: 'muted' }, 'No music.'),
    h('div', { class: 'bar' }, 'Volume', vol, 'Start the song at', start, 's'),
    h('div', { class: 'bar' },
      h('button', { class: 'primary', onclick: async () => { const f = await rs.pick({ title: 'Song', filters: [{ name: 'Audio', extensions: ['mp3', 'wav', 'm4a', 'aac', 'aif', 'aiff'] }] }); if (f) await redo(['music', S.dir, f, '--volume', vol.value, '--start', start.value], 'Adding music'); } }, m ? 'Choose another song…' : 'Choose song…'),
      m ? h('button', { onclick: () => redo(['music', S.dir, rp(m.file), '--volume', vol.value, '--start', start.value], 'Updating music') }, 'Save volume & start') : null,
      m ? h('button', { class: 'ghost', onclick: () => redo(['music', S.dir, 'none'], 'Removing music') }, 'Remove') : null));
  showLatest();
}

// ---------- export
function exportStep(panel) {
  const fin = out('final');
  panel.append(...head('Export', `Makes the final 1080×1920 reel in ${S.info ? S.info.settings.finished_folder : 'your finished folder'}, using the captioned video from Caption Studio. The reel then moves to Done.`));
  if (fin && S.p.steps.export) panel.append(h('p', {}, '✓ ' + fin), h('div', { class: 'bar' }, h('button', { onclick: () => rs.reveal(fin) }, 'Show in Finder')));
  const go = async extra => {
    const name = S.p.name;
    try { await run(['export', S.dir, ...extra], 'Exporting'); } catch (e) { return; }
    const r = (await run(['list'], 'Loading', { quiet: true })).reels.find(x => x.group === 'Done' && x.name === name);
    await open(r ? r.dir : S.dir, 'export');
  };
  panel.append(h('div', { class: 'bar' },
    h('button', { class: 'primary', disabled: !S.p.steps.colour, onclick: () => go([]) }, 'Export reel'),
    h('button', { disabled: !S.p.steps.colour, onclick: () => go(['--no-captions']) }, 'Export without captions')));
  showLatest();
}

// ---------- settings
const SETF = { sReels: 'reels_folder', sFinished: 'finished_folder', sLog: 'shot_log', sVoice: 'voice_sample', sVoiceText: 'voice_sample_text' };
async function keyState() { S.info = await rs.info(); $('#sKeyState').textContent = S.info.key_saved ? 'A key is saved in your Keychain.' : S.info.has_key ? 'Using a key from your Terminal setup.' : 'No key saved.'; }
$('#setBtn').onclick = async () => {
  const s = await rs.getSettings();
  for (const [id, k] of Object.entries(SETF)) $('#' + id).value = s[k] || '';
  $('#sKey').value = ''; await keyState(); $('#setDlg').showModal();
};
document.querySelectorAll('[data-pick]').forEach(b => b.onclick = async () => {
  const f = await rs.pick({ kind: b.dataset.file ? 'file' : 'folder', title: 'Choose' }); if (f) $('#' + b.dataset.pick).value = f; });
$('#sKeySave').onclick = async () => {
  const r = await rs.saveKey($('#sKey').value);
  if (r.error) { $('#sKeyState').textContent = r.error; return; }
  $('#sKey').value = ''; await keyState(); $('#sKeyTest').click();
};
$('#sKeyDel').onclick = async () => { await rs.saveKey(''); await keyState(); };
$('#sKeyTest').onclick = async () => {
  $('#sKeyState').textContent = 'Checking…';
  const r = await rs.testKey();
  $('#sKeyState').textContent = r.ok ? '✓ Claude accepted the key.' : '✗ ' + r.error;
};
$('#setDlg').addEventListener('close', async () => {
  if ($('#setDlg').returnValue !== 'ok') return;
  if ($('#sKey').value.trim()) {   // a key typed in and then "Save settings" pressed: save it too
    const r = await rs.saveKey($('#sKey').value); $('#sKey').value = '';
    if (r.error) alert(r.error);
  }
  const s = {}; for (const [id, k] of Object.entries(SETF)) s[k] = $('#' + id).value.trim();
  if (s.voice_sample && !(await rs.getSettings()).voice_python) s.voice_python = '';
  await rs.setSettings(s); S.info = await rs.info();
  if (S.dir) show(S.step); else home();
});

rs.info().then(i => { S.info = i; }).finally(home);
