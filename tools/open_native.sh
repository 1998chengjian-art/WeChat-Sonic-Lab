#!/bin/bash
# Keep the USB source running before bringing up XCTest. No suite launch.
set -euo pipefail
umask 077
export LC_ALL=en_US.UTF-8 LANG=en_US.UTF-8
cd "$(dirname "$0")/../.."
echo '正在启动独立的本机 Sonic。请让两台手机停在微信「我」页。'
python3 -B submission/tools/lab.py server
python3 -B submission/tools/lab.py agent
PYTHONPATH="$PWD/submission/tools" python3 -B - <<'PY'
from preview import idle,db,demand
idle()
demand(db("select project_name from projects where id=1")=="WeChat iOS Lab","Wrong project")
PY
viewer="$HOME/Applications/WeChat Lab USB.app"
running=no
if /usr/bin/pgrep -f "^$viewer/Contents/MacOS/Screen$" >/dev/null; then running=yes; fi
if bash submission/tools/build_screen.sh; then
    if [[ "$running" = no ]]; then
        echo '正在连接 USB 预览，等待两路视频就绪。'
        sleep 7
    fi
else
    echo '投屏未打开，请单独检查 WeChat Lab USB。'
fi
PYTHONPATH="$PWD/submission/tools" python3 -uB - <<'PY'
from pair import boot, certificate, check, inspect, online
from registered import wait
from preview import idle
idle()
for role in 'AB':
    try:
        inspect(role)
        if not certificate(role):
            print(role,'驱动签名需更新')
            continue
        wait(role,60)
        if not online(role):
            print(role,'设备未上线')
            continue
        boot(role)
        check(role)
    except Exception:
        print(role,'请检查 USB、信任、驱动签名及屏幕解锁。浏览用例无需连接手机。')
PY
echo '左边操作原生 Sonic，右边观察 A 15 Pro 和 B 12 Pro。此时没有开始录屏。'
echo '05 包含 12 类消息、语音和视频通话以及双机只读复核，共 15 条。运行前在 Mac 确认本轮范围。'
echo '运行前若已锁屏会尝试唤醒，请按需本人验证，回到微信「我」后等待，不要重复点击。'
python3 -Bu submission/tools/native_window.py "$@"
