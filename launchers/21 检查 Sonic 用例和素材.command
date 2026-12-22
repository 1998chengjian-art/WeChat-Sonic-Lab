#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
if [[ -f tools/check_demo.py ]]; then cd ..; fi
if [[ -t 0 ]]; then
  trap 'echo; read -r -p "按回车关闭窗口。" ignored || true' EXIT
fi
if [[ -x "$PWD/lab/venv/bin/python3" ]]; then
  export PATH="$PWD/lab/venv/bin:$PATH"
fi
echo '仅检查这台 Mac 上的 Sonic、用例和素材，不接管手机，不发送、不拨号、不付款。'
python3 -B submission/tools/check_demo.py
echo '查看下方历史报告。当前自检结果不计入真机通过次数。'
python3 -B submission/tools/acceptance.py
