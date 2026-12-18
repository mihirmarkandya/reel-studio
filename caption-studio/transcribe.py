#!/usr/bin/env python3
"""Run Whisper (mlx, on-device) on a 16 kHz wav and write word-timed JSON.
Usage: transcribe.py audio.wav out.json <lang|auto|hinglish> <model-repo>"""
import json, sys

wav, out, lang, model = sys.argv[1:5]
import mlx_whisper

kw = dict(path_or_hf_repo=model, word_timestamps=True, verbose=False,
          condition_on_previous_text=False, hallucination_silence_threshold=1.0)
if lang == 'hinglish':
    # Roman-script Hindi + English: steer Whisper away from Devanagari / translation
    kw.update(language='en', initial_prompt='Haan yaar, hum Shimla ja rahe hain. It was so good, bilkul worth it! Chalo, let\'s go.')
elif lang != 'auto':
    kw['language'] = lang

r = mlx_whisper.transcribe(wav, **kw)
words = []
for seg in r.get('segments', []):
    for w in seg.get('words', []):
        t = w['word'].strip()
        if t:
            words.append({'w': t, 's': round(w['start'], 3), 'e': round(w['end'], 3)})
json.dump({'language': r.get('language'), 'text': r.get('text', '').strip(), 'words': words}, open(out, 'w'), ensure_ascii=False)
