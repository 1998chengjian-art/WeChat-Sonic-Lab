#!/bin/bash
set -euo pipefail
umask 077
export LC_ALL=en_US.UTF-8 LANG=en_US.UTF-8
cd "$(dirname "$0")/../.."
if [[ -t 0 ]]; then
  trap 'echo; read -r -p "按回车关闭窗口。" ignored || true' EXIT
fi
python3 -Bu submission/tools/configure_card.py
