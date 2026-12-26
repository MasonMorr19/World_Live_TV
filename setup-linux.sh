#!/bin/sh
set -eu
cd "$(dirname "$0")"
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
printf 'Next: .venv/bin/python caption_worker.py --language tr --prepare\n'
