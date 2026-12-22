#!/bin/bash
set -euo pipefail
umask 077
export LC_ALL=en_US.UTF-8 LANG=en_US.UTF-8
cd "$(dirname "$0")/../.."
if [[ -t 0 ]]; then
  trap 'echo; read -r -p "按回车关闭窗口。" ignored || true' EXIT
else
  exit 1
fi
printf '%s\n' '请先用 13 启动服务，确认两台手机在微信「我」。' \
   '录制只包含 Sonic 和 A、B 完整手机画面，无声。请先关闭私人通知。' \
   '01  设置实录，手机 A 操作，B 待机' \
   '02  消息实录，12 种真实消息，只发给确认的一个联系人' \
   '03  只读核对两机的已有测试文字与消息入口，不发消息' \
   '04  双机实录，真实发文字和图片，拨打语音、视频各一次' \
   '05  双机 15 条，12 类消息、语音通话、视频通话、只读复核，无付款' \
   '合并  对选定的原片按顺序整体加速到 5 分钟内，保留原片'
read -r -p '输入 01、02、03、04、05 或 合并，其他输入退出。' which_run
case "$which_run" in
  01|03)
    read -r -p '双方同意本地录制，请输入 录制一轮 确认。' check
    [[ "$check" == '录制一轮' ]] || exit 0
    python3 -Bu submission/tools/studio.py "${which_run#0}" --show --full
    ;;
  02|04|05)
    python3 -Bu submission/tools/record_pair.py "$which_run"
    ;;
  合并)
    for clip in private/recordings/studio-[1-5]-*.webm; do
      if [[ -f "$clip" ]]; then echo "${clip##*/}"; fi
    done
    printf '%s\n' '输入实际的 套件号-报告号，用空格分隔。示例 1-38 表示设置套件的第 38 号报告。' \
       '请先在 Sonic 核对报告结果，失败录像仅用于排查。'
    read -r -a clips
    python3 -Bu submission/tools/join_recordings.py "${clips[@]}"
    ;;
  *) exit 0 ;;
esac
