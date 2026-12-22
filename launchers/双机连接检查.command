#!/bin/bash
set -eu
cd "$(dirname "$0")/../.."
python3 submission/tools/lab.py server
python3 submission/tools/lab.py agent
open "$HOME/Applications/WeChat Lab USB.app"
python3 submission/tools/pair.py setup
