#!/bin/bash
set -euo pipefail
export LC_ALL=en_US.UTF-8 LANG=en_US.UTF-8
cd "$(dirname "$0")/../.."
if [[ -t 0 ]]; then
  trap 'echo; read -r -p "按回车关闭窗口。" ignored || true' EXIT
fi
echo '只读检查。不会安装、运行测试或发送消息。'
python3 -B submission/tools/acceptance.py --assets
