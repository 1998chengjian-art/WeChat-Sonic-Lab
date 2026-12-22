#!/bin/bash
set -eu
cd "$(dirname "$0")/../.."
python3 submission/tools/lab.py stop
python3 submission/tools/wda_session.py stop B
python3 submission/tools/wda_session.py stop A
