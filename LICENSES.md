# What is inside Reel Studio, and its licences

Reel Studio itself is made by Mihir Markandya for friends and family. Please don't sell it.

| Part | Licence | Notes |
|---|---|---|
| **ffmpeg** (video engine, build with x264, x265, vidstab, zimg) | **GPL v3** | Source code: https://ffmpeg.org/download.html and https://github.com/FFmpeg/FFmpeg . Because ffmpeg is GPL, you may share this app only together with this notice. |
| Electron (the app window) | MIT | https://www.electronjs.org |
| Python 3.12 | PSF licence | https://www.python.org |
| mlx-whisper, MLX, numpy, scipy | MIT / BSD | on-device speech timing |
| Whisper large-v3-turbo model | MIT | downloaded once on first use from Hugging Face (about 1.6 GB) |
| Anthropic Python SDK | MIT | only used if you add a Claude API key |
| **Aparika's handwriting font** | Personal, used with Aparika's permission | Please don't reuse it outside this app without asking her. |
| Other caption fonts | Google Fonts (mostly OFL) | loaded from the internet by Caption Studio |

## Costs and limits
- Everything above is free.
- **Claude features** (Shot assistant, "Let Claude pick all") use your own API key and cost real money: about 8 cents for the first Shot assistant question, about 2 cents each after, about 20 cents for "Let Claude pick all". Without a key everything else works.
- **Voice cloning** (F5-TTS) is **not included**. Its model weights are non-commercial only.
- Music: only a song you choose yourself. Songs have their own copyright; check the rules of where you post.
