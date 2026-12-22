#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ -f submission/demo_bubble_sort.py ]]; then cd submission; fi
test -f demo_bubble_sort.py
echo '先打开 demo_bubble_sort.py，改第一组数字，点绿色三角运行。'
echo '讲代码看 bubble_sort.py。运行测试在 PyCharm 终端输入下面一行。'
echo "python3 -m unittest discover -s tests -p 'test_sort.py' -v"
for ide in "$HOME/Applications/PyCharm CE.app" "/Applications/PyCharm CE.app" "$HOME/Applications/PyCharm.app" "/Applications/PyCharm.app"; do
  if [[ -d "$ide" ]]; then
    open -a "$ide" "$PWD"
    exit 0
  fi
done
echo '没找到 PyCharm，直接在终端演示。'
python3 -B demo_bubble_sort.py
python3 -B -m unittest discover -s tests -p test_sort.py -v
if [[ -t 0 ]]; then read -r -p "按回车退出。" _ || true; fi
