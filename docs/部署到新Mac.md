# 在新 Mac 部署 Sonic 并接入两台 iPhone

只想打开 Sonic 的话，完成第 1 节即可。想看测试设计，可以直接打开[三语用例和原生步骤](三语用例步骤.md)。双机实操从第 3 节开始，安装和导入都不会主动发消息、拨号或转账。

## 1. 启动本机服务

已在 Intel Mac、macOS 14、Python 3.9、JDK 17 上验证独立安装。安装器也为 Apple Silicon 选择 arm64 发行包，尚待在该机型实测。请用普通用户运行，提前安装 Git、Python 3 和 Homebrew。已有 JDK 17 的用户可跳过第一行，在需要时设置 `JAVA_HOME`。

以下命令适用于首次部署。选一个新的父目录，逐行执行，遇到错误先停止。若使用源码压缩包，将解压得到的仓库目录改名为 `submission`，放入同一父目录，跳过克隆命令。

```bash
brew install openjdk@17
mkdir "$HOME/WeChat-Sonic"
cd "$HOME/WeChat-Sonic"
git clone https://github.com/1998chengjian-art/WeChat-Sonic-Lab.git submission
cd submission
python3 -B tools/setup_mac.py
python3 -B tools/lab.py status
open http://127.0.0.1:19840
```

看到 `Sonic ready` 后，打开 `../private/login.txt` 查看本机地址、账号和随机密码。请在停止共享屏幕后查看。登录后会看到空项目 **WeChat iOS Lab**。此时 web、guard、mysql、gateway、folder、controller 应各有一个进程号，agent 显示 `None` 属于正常状态。

安装器通过 HTTPS 下载 [Sonic Server](https://github.com/SonicCloudOrg/sonic-server) 与 [Web](https://github.com/SonicCloudOrg/sonic-client-web) 的官方公开镜像层，只提取 JAR 和静态文件。另行下载 [Sonic Agent](https://github.com/SonicCloudOrg/sonic-agent/releases/tag/v2.7.2)、[WebDriverAgent](https://github.com/SonicCloudOrg/sonic-ios-wda/tree/7c702a0509a1178968526597a344990a46dbdd8b)、[MySQL](https://downloads.mysql.com/archives/community/) 和 [Caddy](https://github.com/caddyserver/caddy/releases/tag/v2.9.1)。每份文件都在解压前校验摘要。MySQL 和 Java 进程直接在 Mac 上运行，全程无需安装 Docker 或登录镜像仓库。

| 路径 | 内容 |
| --- | --- |
| `submission/` | Git 管理的代码、用例、测试和文档 |
| `../artifacts/` | 校验过的下载缓存和 Caddy 程序 |
| `../lab/` | 独立数据库、Web、服务、Agent、进程号和日志 |
| `../private/` | 仅本机保存的账号、设备绑定、联系人、证据和录像 |
| `../src/sonic-ios-wda/` | 由设备所有者自行签名的 Xcode 工程 |

所有命令默认从 `submission` 执行。只在这个目录做 Git 提交。保留 `lab` 与 `private` 的对应关系。请勿将本机端口转发到公网。

### 重启、检查与恢复

- 日常启动用 `python3 tools/lab.py server`。空闲时用 `python3 tools/lab.py stop` 停止本实例，运行中的套件需先结束。
- 若需分步安装，首次将安装命令换成 `python3 tools/setup_mac.py --prepare-only`。这一步只准备文件和新数据目录。首次启动依次执行 `python3 tools/lab.py server`、`python3 tools/platform_api.py --project-only`，完成本地账号和项目创建。
- 若端口冲突，先检查 19840、19841、19843、19844、19846、19852 的占用。安装器会在启动前停止安装，保留已有服务。连接手机时还要预留 19845、19847、19848 和 19849。
- 下载失败可在网络恢复后重跑安装命令。也可在一台已安装的同架构电脑上复制缓存中的 `.tgz`、`.tar.gz`、`.zip` 文件到单独目录，使用 `--cache-dir /绝对路径/缓存`。校验失败时先移走有问题的压缩包，再重新下载。
- 若已有 `lab` 或 `private`，安装器会拒绝覆盖。若仅首次启动中断，先看 `../lab/logs/` 下对应服务的日志，恢复后执行上面的两条首次启动命令。不要重新初始化数据库。

## 2. 运行离线测试

以下命令还会准备双机脚本使用的 Python 环境。可用 Python 3.9 至 3.12。FFmpeg 提供视频测试需要的 ffprobe。

```bash
brew install ffmpeg
python3 -m venv ../lab/venv
source ../lab/venv/bin/activate
python3 -m pip install -r requirements-mac.txt
python3 -B -m unittest discover -s tests -v
```

每次重新打开终端时，先进入 `submission` 并激活同一环境。通过离线测试只能说明本地代码通过检查，双机送达和接通时长以真机报告为准。

## 3. 给两台 iPhone 绑定各自的身份

准备完整 Xcode、Google Chrome、两条数据线和已同意参加测试的微信账号。保持微信中文界面，A 为左侧发送端，B 为右侧接收端。原设备为 15 Pro 和 12 Pro。换机后重新核对屏幕尺寸、微信版本与元素定位。

```bash
brew install libimobiledevice libusbmuxd
for tool in iproxy idevicepair idevice_id; do
  if [ ! -x "../lab/ios/bin/$tool" ]; then
    ln -s "$(command -v "$tool")" "../lab/ios/bin/$tool"
  fi
done
xcrun clang -fobjc-arc -framework Vision -framework Foundation -framework CoreGraphics tools/locate.m -o ../lab/bin/locate
open ../src/sonic-ios-wda/WebDriverAgent.xcodeproj
```

在 Xcode 选择 WebDriverAgentRunner 的 Signing & Capabilities，选择自己的 Team、开启自动签名，并填写唯一的 Bundle Identifier。手机需本人解锁、信任 Mac、开启开发者模式并按系统提示确认 UI 自动化。通过 Xcode 的 Devices and Simulators 核对每台手机的 Identifier，或分别单独接线执行 `../lab/ios/bin/idevice_id -l`。两台接好后，按下表在 `../private/` 中创建 UTF-8 纯文本文件，每个文件只有一行，文件名不加扩展名。

| 文件 | 填入的内容 |
| --- | --- |
| `bundle` | Xcode 中的 Runner Bundle Identifier，不追加 `.xctrunner` |
| `phone` | A 的设备标识，去掉连字符 |
| `phone-b` | B 的设备标识，必须与 A 不同 |
| `preview-contact` | A 微信中 B 的唯一准确备注 |
| `peer-b` | B 微信中 A 的唯一准确备注 |

只保留一个监听 USB 的 Sonic Agent。确认这台 Mac 没有其他项目使用手机，再依次执行以下命令。

```bash
chmod 600 ../private/{bundle,phone,phone-b,preview-contact,peer-b}
python3 tools/platform_api.py
python3 tools/lab.py agent
```

在 Sonic 设备中心等两台上线，再让两台微信停在「我」页，执行以下命令。首次签名需要在手机上确认开发者信任。若出现此提示，确认后再继续。

```bash
python3 tools/pair.py setup
python3 tools/install_cases.py
python3 tools/sonic_catalog.py
bash tools/open_native.sh
```

## 4. 查看套件，准备实测

1. 在原生 Sonic 打开 **WeChat iOS Lab → 测试用例管理 → 测试套件**，查看 01～05。这里只在全新的专用实例中导入，脚本依赖项目 1、Agent 1 和固定套件顺序。
2. 先核对左 A 右 B 的投屏与真实账号。套件调度绑定 A，B 由配对步骤操作。不要给两台分别重复下发同一套发送流程。
3. 需要实测前，按 [README 的素材步骤](../README.md) 在 A 准备专用样本，用 `python3 tools/configure_card.py` 配置已获同意的测试名片。先看[测试结果与验收状态](REVIEW.md)，明确哪些流程还有待验证。
4. 02 会真实发送消息，04 包含通话，05 共 15 条，语音和视频通话后以 P01 双机只读复核结束。只查看代码或检查部署时不要点击这些套件的运行按钮。需现场演示时查看[用例步骤](三语用例步骤.md)和[录屏方法](原生录屏.md)。
