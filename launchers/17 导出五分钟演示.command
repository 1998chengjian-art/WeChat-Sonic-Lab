#!/bin/bash
set -euo pipefail
export LC_ALL=en_US.UTF-8 LANG=en_US.UTF-8
cd "$(dirname "$0")/../.."
if [[ -t 0 ]]; then
  trap 'echo; read -r -p "按回车关闭窗口。" ignored || true' EXIT
fi
echo '只处理本机录屏。保留原片，另存完整无声 MP4 和倍速说明。'
python3 -B submission/tools/fit_video.py "$@"
