# World Live TV 📺

**Watch, listen, learn — in your language.** A local-first desktop web app for exploring official broadcasts and generating readable bilingual captions for spoken media, including videos with no usable subtitles. Use it on a conventional computer, or alongside Meta Quest Browser and its official casting feature.

## Quick start

**Already have the BashTat captioning dependencies and cached models?** Run `Start-World-Live-TV.bat` (Windows) or `sh start-linux.sh` (Linux). The dashboard opens at `http://127.0.0.1:8780/`.

**New computer:** install Python 3.11–3.13 and Chrome or Edge. Windows: run `Setup-Windows.bat`, then `Prepare-Models-Windows.bat`. Linux: install Python/venv using your distro package manager, run `sh setup-linux.sh`, then `.venv/bin/python caption_worker.py --language tr --prepare`. Supported `--language` values: `tr`, `tl`, `ba`, `ru`, `tt`. Explicit model preparation downloads several GB once; downloading is never automatic during a normal session. Turkish and Tagalog share Whisper small. Bashkort/Tatar/Russian share the GigaAM models. All modes use the NLLB English translator.

1. Choose a channel or other legitimately accessible spoken video. Open on its original provider in Chrome/Edge.
2. Choose the spoken language, select **Start captions**, and wait for Ready. The first CPU startup can take a few minutes.
3. Click **Share video tab**. Choose the actual video tab, enable the browser's tab-audio checkbox, and press Share. The browser permission is always user-controlled.
4. Click **Open caption reader**. Place the video and reader beside each other. The reader keeps 24 recent source/English caption pairs and never captures audio itself. English arrives asynchronously under the matching original line.
5. Stop sharing in the browser and click **Stop** in the dashboard when finished. This clears the worker's in-memory history. Close the launcher terminal with Ctrl+C to end the local dashboard.

## Quest 2 / 3 family: headset-led viewing

- Meta Quest Browser can show a separate web window with the same live captions. Install official [Android platform-tools](https://developer.android.com/tools/releases/platform-tools); enable developer mode and USB debugging on **your own** Quest. Plug in a data cable and authorize the PC. Put `adb` on PATH, or run `python world_live_tv.py --adb "PATH_TO_ADB"`. Click **Link Quest USB** in the dashboard. It targets exactly one detected authorized USB Quest, never other attached devices. No Wi-Fi device scanning.
- In Quest Browser, open `http://localhost:8780/` for the directory and `http://localhost:8781/view` in a separate browser window for read-only captions. Keep the cable connected during this setup. Custom ports are available (`--port`, `--caption-port`).
- To let someone on a laptop view the headset rather than control it, use [Meta's official casting instructions](https://www.meta.com/help/quest/192719842695017/). Open `https://horizon.meta.com/casting` on the computer, sign into your own Meta account, and initiate casting from the headset on the required network. This is not PC VR/Link or Remote Desktop. Keep microphone audio muted; share the casting tab's program audio only if permitted and available. A different person can use the laptop independently. Do not capture other people's voices without consent.
- Audio sharing from a Quest casting tab, and the simultaneous Quest media/caption window layout, are **experimental and require device testing**. The laptop tab-to-caption path and side-by-side reading layout have been demonstrated on Windows; a Quest-specific end-to-end casting-plus-caption test is not yet verified. Some services restrict casting, playback, windowing, or regional access. Respect those restrictions. Never use this app to bypass DRM or copy media.

## Capabilities and limits

- Local catalog: five Filipino sources and Turkish, Bashkort and Tatar TV/news/drama options, plus an official movie listing. Links only; playback is not guaranteed and may require accounts or subscriptions.
- Turkish and Tagalog: faster-whisper-small INT8 CPU. Bashkort/Russian: GigaAM CPU; Tatar currently uses an approximate multi-language mode, not a dedicated Tatar ASR model. English: NLLB-200 distilled 600M on CPU. Fast speech, names, accents, lyrics/noise, and low-resource languages can yield mistakes. Intended for spoken language study, not music transcription or authoritative translation. In-flight work can be dropped if CPU cannot keep pace; translations are asynchronous.
- Windows localhost service and Quest USB reverse mapping only. Linux launcher supplied, Linux physical runtime pending. No native Quest APK, no online AI accounts, no media download, no restreaming, no audio/video recording, no transcript files, and no default microphone access. The browser opens the publisher's player; this app processes audio only after explicit tab sharing. Caption events are bounded to 256 recent in RAM and reading UI to 24 pairs. No telemetry by the app. Third-party streaming and casting providers have their own terms, data usage and sign-in. To stop all processing, Stop sharing and Stop captions.

## Architecture

`world_live_tv.py` serves the loopback-only dashboard (8780), validates local requests and manages only its own caption worker. `caption_worker.py` uses the selected tab audio on loopback (8781), speech engines, a bounded queue and a paired read-only captions endpoint. The authorized Quest USB link forwards those local ports without changing firewall or sharing across the network. `static/channels.json` contains official site links. Model weights are deliberately not bundled or published.

## Models and attribution

Adapted from the user's BashTat Palace live-caption and reading tools. Preserve the third-party MIT notice at `caption/vendor/LICENSE.turkic` for the Kazakh-to-Bashkir corrector. This repository currently has no new project-wide public license; the repository owner can choose one separately. Dependencies and downloaded model weights have their own terms. See `caption/models.json`: GigaAM Bashkort/Russian and faster-whisper small (MIT), optional Tatar model (CC-BY-NC-4.0, not bundled or used by default), NLLB-200 distilled 600M (CC-BY-NC-4.0; noncommercial study use). No models, recordings, captions, credentials or private device identifiers in version control. The first release defaults to built-in language cues for Bashkort/Tatar/Russian rather than executing externally supplied language-ID Python code.

## Development

`python -m unittest discover -s tests -v` runs synthetic/local protocol tests; the app's normal startup never downloads media or models. The dashboard and engine are separate so simply browsing channels does not start any audio processing. Report device-specific issues with non-sensitive diagnostics, not program recordings or private transcripts.
