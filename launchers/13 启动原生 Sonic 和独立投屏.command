#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
trap 'if [[ $? != 0 && -t 0 ]]; then read -r -p "启动中止。按回车退出。" _ || true; fi' EXIT
bash submission/tools/open_native.sh "$@"
