#!/bin/bash
# Manual operator only. Record the main display with the macOS CLI, no audio.
set -euo pipefail
umask 077
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
export LC_ALL=en_US.UTF-8 LANG=en_US.UTF-8
cd "$(dirname "$0")/../.."
target="$PWD/private/desktop-recordings"

fail() { printf '%s\n' "$*" >&2; exit 1; }

# Only publish a completed video with one enabled video track and no audio.
verify_video() {
    [[ -s "$1" ]] || return 1
    local report
    report=$(LC_ALL=C /usr/bin/avmediainfo "$1" --brief) || return 1
    LC_ALL=C /usr/bin/awk '
        /^Duration:/ {duration=$2+0}
        /^Track [0-9]+: Video, Enabled,/ {video++}
        /^Track [0-9]+: Audio/ {audio++}
        /^Movie analyzed with 0 error/ {ok=1}
        END {
            if (!(duration>0 && video==1 && !audio && ok)) exit 1
            printf "视频时长 %.1f 秒，1 路画面，无音轨。\n", duration
        }
    ' <<< "$report"
}

[[ -x /usr/sbin/screencapture && -x /usr/bin/avmediainfo ]] || fail '请在装有 screencapture 和 avmediainfo 的 Mac 上操作。'
[[ -d private && ! -L private && -O private && -w private ]] || fail '请检查实验室 private 目录的归属和权限。'
[[ ! -L "$target" && ( ! -e "$target" || ( -d "$target" && -O "$target" && -w "$target" ) ) ]] || fail '录制目录不可用，请检查 private/desktop-recordings。'
if [[ $# == 1 && "$1" == --check ]]; then
    echo '仅检查程序路径和项目已有的测试视频，不访问屏幕。'
    verify_video "$PWD/submission/cases/fixtures/wx-lab.mp4" || fail '样片校验失败。'
    exit 0
fi
[[ $# == 0 ]] || fail '仅支持无参数启动或 --check 离线检查。'
[[ -t 0 && -t 1 && -z "${SSH_CONNECTION:-}${SSH_TTY:-}${SSH_CLIENT:-}" ]] || fail '录屏需在本机终端由本人确认。'
[[ "$EUID" == "$(/usr/bin/stat -f %u /dev/console)" ]] || fail '请以当前桌面登录用户操作。'

cat <<'INSTRUCTIONS'
录制原生桌面 · 仅 Mac 主显示器 · 无声 · 显示鼠标点击
1. 先用 13 打开 Sonic 和独立 USB 投屏，确认左右两窗都在主显示器，A、B 画面正常。
2. 主屏所有可见内容都会入镜。请收起私人窗口和通知，确认参与人同意录制。
3. 输入大写 START 并回车，随后有 6 秒按 ⌘H 隐藏终端。看到录制状态后再点 Sonic 运行。
4. 结束时点菜单栏的停止录制按钮，或切回本终端按回车。等到打印保存路径再关窗口。
此命令只录桌面，不运行套件。录制期间请勿输入密码或展示支付画面。
INSTRUCTIONS
if ! IFS= read -r -t 90 -p '本人确认开始录制，请输入 START，其他输入取消 > ' answer || [[ "$answer" != START ]]; then
    echo '已取消，未录制。'
    exit 0
fi
echo '请现在按 ⌘H 隐藏终端。倒计时内可按 Ctrl+C 取消。'
sleep 6
mkdir -p "$target"
folder=$(mktemp -d "$target/$(date +%Y%m%d-%H%M%S).XXXXXX")
pending="$folder/recording.mov"
# -D 1 confines capture to the primary display. Deliberately omit -g/-G.
if ! /usr/sbin/screencapture -v -D 1 -k -x "$pending"; then
    fail "录制未正常结束，请检查终端的屏幕录制权限和磁盘空间。可核对目录 $folder"
fi
if ! verify_video "$pending"; then
    fail "未确认完整的无声视频，请核对文件和录屏权限。未交给后处理。目录 $folder"
fi
mv "$pending" "$folder/original.mov"
printf '已保存在本机\n%s\n' "$folder/original.mov"
