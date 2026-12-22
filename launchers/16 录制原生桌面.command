#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
if [[ -t 0 ]]; then
    trap 'echo; read -r -p "按回车关闭窗口。" ignored || true' EXIT
fi
/bin/bash submission/tools/record_desktop.sh
