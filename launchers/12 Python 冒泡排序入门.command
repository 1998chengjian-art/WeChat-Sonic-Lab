#!/bin/bash
set -euo pipefail
export LANG=en_US.UTF-8 LC_ALL=en_US.UTF-8
cd "$(dirname "$0")/.."

printf '\nPython 冒泡排序  ·  先猜，再按回车看答案\n'
printf '目标是从小到大。左边比右边大，就把它们交换。\n'
printf '每一轮都从最左边开始。\n\n'

sed -n '1,6p' lesson/bubble_sort_start.py
printf '\n'
result=$(python3 -B bubble_sort.py --practice 4 2 3 1)
while IFS= read -r line <&3; do
  case "$line" in
    "比较 "*" → "*)
      pair=${line%% → *}
      if [[ -t 0 ]]; then
        printf '%s，要换位置吗？  [回车看结果] ' "$pair"
        read -r ignored || exit 0
      else
        printf '%s\n' "$pair"
      fi
      printf '   → %s\n' "${line#* → }"
      ;;
    "第 "*) printf '\n%s\n' "$line" ;;
    *) printf '%s\n' "$line" ;;
  esac
done 3<<<"$result"

printf '\n试着解释，为什么第 2 轮比较 2 和 3 时不需要交换？\n'
printf 'I compare two neighbors. If the left number is bigger, I swap them.\n'
printf '下一步可打开「04 演示冒泡排序.command」练习升序、降序及对象排序。\n'
if [[ -t 0 ]]; then
  read -r -p "按回车退出。" ignored || true
fi
