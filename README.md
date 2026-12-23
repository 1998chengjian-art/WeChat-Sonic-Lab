# Sonic iOS lab

This is a WeChat adaptation of a BOTIM assignment. The signed iOS tests use personal devices and a separate local Sonic project. The interviewer approved using WeChat for this exercise. Results here apply only to WeChat. The repository contains no Apple accounts or personal device configuration.

### Reviewing the assignment

- For the [submission index](docs/REVIEW.md), start with the evidence and scope table. The recorded results for each suite are independent.
- Task 1 uses [one exported catalog](cases/sonic.json) and a [step-by-step case list](docs/三语用例步骤.md). The export is a project-specific format for [the installer](tools/install_cases.py). For the actions, design choices and execution path, see the sections below.
- Task 2 needs only Python. Run `python3 demo_bubble_sort.py` and `python3 run_sort_tests.py` from this folder. Read [the algorithm walkthrough](docs/BUBBLE_SORT.md) for the manual trace and complexity analysis.

### Verified on the devices

Settings suite 01 passed nine cases in each of reports #27, #28 and #29. The combined demonstration passed all 15 cases in [report #51](docs/report-51.md), including two-device receipts for the twelve message types, auto-answer for two calls and a final read-only check. [Independent message reports #56, #57 and #58](docs/standalone-02.md) each passed 12/12 with verified receipts on both devices and a return to the Me tab. Raw phone recordings are kept out of this public repository.

## Quick start on macOS · 本机部署

Use a dedicated, empty parent directory on macOS 14 with Git, Python 3.9+ and JDK 17. The checkout name `submission` matters. Keep the database, downloaded binaries, generated passwords and signing files outside Git. [中文部署与双机接入](docs/部署到新Mac.md)

```bash
brew install openjdk@17
mkdir "$HOME/WeChat-Sonic" && cd "$HOME/WeChat-Sonic"
git clone https://github.com/1998chengjian-art/WeChat-Sonic-Lab.git submission
cd submission
python3 -B tools/setup_mac.py
open http://127.0.0.1:19840
```

For the server JARs and web assets the installer downloads pinned official release layers over HTTPS and extracts files directly on the host. MySQL, Caddy and the Agent run as local processes. The installer checks pinned downloads, initializes a new MySQL database and starts the local Sonic UI, backend and run guard. No Docker engine is needed. Use the new local credentials in `../private/login.txt`. The initial project is empty. Signing the iOS driver, connecting devices and importing the catalog are separate steps. Setup never starts a suite. Messaging and calls require explicit confirmation before each run.

After first setup, use `python3 tools/lab.py server` to start the server again, `python3 tools/lab.py status` to check it and `python3 tools/lab.py stop` when idle. For a staged installation, run `python3 tools/setup_mac.py --prepare-only` instead of the initial setup above, then `python3 tools/lab.py server` and `python3 tools/platform_api.py --project-only`. To run offline tests, install the optional [Mac dependencies](requirements-mac.txt) and FFmpeg as described in the [setup guide](docs/部署到新Mac.md).

## Pick a scope

| Suite | Purpose | Devices | Side effects |
| --- | --- | --- | --- |
| 01 | S01–S09 verify settings and subpages | A | Read-only checks |
| 02 | Twelve message types in one independent run | A and B | Real sends to one consenting contact |
| 03 | P01 checks the paired conversations and controls | A and B | No send or call |
| 04 | M01, M04, L01 and L02 | A and B | Test text, photo, voice call and video call |
| 05 | Twelve message cases, L01, L02, then P01 | A and B | Real sends and calls |

The export defines 24 unique cases across five suite plans. Suite 05 reuses 15 cases. The demonstration profile used for the three standalone passes has 02 and 05 available. A new lab can import the full catalog. There is no payment workflow. Run 01 and 02 separately for the assignment. [The review guide](docs/REVIEW.md) separates completed runs from pending checks.

Use [the Mac guide](docs/部署到新Mac.md) for the exact sequence from checkout through device setup. The server can be reviewed without a phone. The physical tests require Xcode, a locally signed WebDriverAgent, owner-approved iOS permissions, the Chinese WeChat UI and users who have agreed to the specific test content. Install WeChat from the App Store and sign in on the devices yourself. Save the approved recipient in Contacts and configure unique, exact local aliases on both phones. The local guard checks prerequisites before the browser dispatches a run. The case installer writes to project 1 on a dedicated new instance. Never point it at another project.

## Open the native UI

Run `bash tools/open_native.sh` from this checkout after completing the device steps. Pick the suite in 测试用例管理 → 测试套件, review the contact and scope, then click 运行 once. Inspect the matching ID under 测试结果分析 → 测试结果. Expand the first failed case and compare its step log, screenshot and timestamp with the Agent log. If using the numbered launchers, open them inside the checkout's launchers directory.

A is the sending iPhone 15 Pro. B is the receiving iPhone 12 Pro. Each has a separate wired driver. Sonic schedules a single primary run on A. Paired steps check B through the companion session on the same Mac. This prevents sending the same sequence from both accounts. The USB preview is for observation. The original Sonic step editor still controls the workflow. Native steps handle reusable navigation and screen checks. Python steps handle paired coordination, media checks and conditional decisions. Prior to any new run, restore both phones to Me and confirm that no previous action is still pending.

## Local setup

My lab uses Intel macOS 14.7.7, Xcode 16.2, JDK 17 for Sonic, Python 3.9, MySQL 8.0.40 and Sonic 2.7.2. The lab runs without Docker. The following notes explain the original manual setup. The quick start above automates the server installation and initial project creation. Skip manual database initialization on an installed machine.

1. Obtain the official [server](https://github.com/SonicCloudOrg/sonic-server), [web](https://github.com/SonicCloudOrg/sonic-client-web), [Agent](https://github.com/SonicCloudOrg/sonic-agent) and [WDA](https://github.com/SonicCloudOrg/sonic-ios-wda) sources or releases. I unpacked cached official release archives into a clean directory and kept independent source snapshots for debugging. Local source revisions for Agent, web, server and WDA are acae68d4abe2, 0ca245d445fa, 90d333c22eb3 and 7c702a0509a1.
2. Keep submission, lab, src, private and artifacts as siblings, with private files mode 0600. Place the MySQL distribution under lab/mysql. Initialize a new empty lab/db with mysqld --no-defaults --initialize-insecure using the lab basedir and datadir. Run the initial setup on loopback only. The first launch installs a random admin password and an application user limited to wechat_lab. Never run initialization on an existing data directory.
3. Put the three executable JARs in lab/jars, frontend assets in lab/web, Caddy in artifacts, and the macOS Agent distribution including its plugins in lab/agent. Make lab/logs, lab/pids, lab/home and lab/bin. Use java 17 and the version-matched plugins. See tools/lab.py for the exact JVM, MySQL, routing and port settings. The standalone layout uses fixed local service discovery with Eureka disabled.
4. From the lab root run `python3 submission/tools/lab.py server`. MySQL listens on 19846. Caddy on 19840 serves the web assets. The loopback guard on 19852 checks the Run request before forwarding it once to the gateway. Other requests go through /server to the gateway on 19841. Controller and folder listen on 19843 and 19844. Wait for loginConfig to return code 2000 before opening the page.
5. Assign a unique bundle ID, personal development team and automatic signing to the WDA Runner in the separate source tree. Put the lab bundle configuration in private/bundle. The script `python3 submission/tools/platform_api.py` registers the first local account, project and Agent in the new instance and writes a local Agent config. Keep its credentials outside the submission. The scripts use a dedicated project 1 and Agent 1 in an empty installation.
6. Install libimobiledevice with its dependencies in lab/ios. Copy the executable wrappers from tools/bin to lab/bin. They restrict port forwarding to loopback and let separate WDA sessions reuse a verified lab XCTest runner. Connect the phone with USB, unlock, trust the Mac and enable Developer Mode. Store the normalized device identifier locally in private/phone, with a second identifier in private/phone-b only for the paired demo. Device choice must never depend on USB enumeration order.
7. Stop any idle personal USB listener before starting this Agent. Run `python3 submission/tools/lab.py agent` for port 19845 and the local debug port 19849. Build WebDriverAgentRunner for the bound phone with Xcode build-for-testing using lab/derived for A and lab/derived-b for B. Allow the device owner to trust only their own developer app and approve UI automation. See tools/pair.py for the command. Run `python3 submission/tools/wda_session.py boot A` and check its status on port 19847. B uses 19848. On A, the USB relay returned connection errors after an automation timeout. Developer Mode, the USB pairing and the signing profile were valid. After operator confirmation we used the paired wired CoreDevice tunnel and the prebuilt test bundle with `python3 submission/tools/wda_session.py boot A --prepared`. Both USB streams resumed. The launcher remembers this route on the local Mac. It does not retry failed sends.
8. Sign in personally to WeChat, Chinese UI. Use the Me tab as the start and end state. For the optional USB viewer compile tools/screen.m with tools/build_screen.sh. Compile tools/locate.m with clang -fobjc-arc -framework Vision -framework Foundation -framework CoreGraphics into lab/bin/locate for the scoped search-header check. Preview does not record video.
9. Review the portable catalog and run `python3 submission/tools/install_cases.py` only on the dedicated instance. This provisions cases, shared steps, locators, parameters and suites without launching tests. Keep the two contact aliases in private/preview-contact and private/peer-b. The local Sonic parameter wxPeer comes from the first file. Run `python3 submission/tools/sonic_catalog.py` to compare each installed step and element to the export. Run `python3 submission/tools/catalog.py` to rebuild the readable step table from the export. Use the browser or `python3 submission/tools/run_settings.py 3` to run the read-only settings suite three times via the API. Review each report and stop on failure. Never retry an uncertain outbound action. Use lab.py stop after testing, then stop both WDA helpers.

## Settings design

The public step launches com.tencent.xin, verifies the expected start screen and enters Settings. The element library uses accessibility IDs or short iOS predicates scoped to a cell. Each scenario verifies visible landmarks and restores Me on the normal path. An unexpected page stops the run, so return to Me before restarting. No persistent preference is changed. The public step uses the Sonic parameter {{wxBundle}}. A scoped optional iOS class chain selects 以后再说 only in a rating alert. No live rating prompt occurred. The required screen assertions stop on a mismatch.

| Case | Page | Screen evidence |
| --- | --- | --- |
| S01 | 设置 | 账号安全、通知、聊天、朋友权限、界面与显示 |
| S02 | 账号安全 | 微信密码 |
| S03 | 通知 | 系统消息通知 |
| S04 | 聊天 | 聊天背景 |
| S05 | 界面与显示 | 多语言 |
| S06 | 朋友权限 | 添加我的方式 |
| S07 | 个人信息与权限 | 授权管理 |
| S08 | 更多 | 系统权限 |
| S09 | 音视频通话 | 使用移动网络改善通话语音质量 |

## Message suite

M01 mixed English, Arabic and emoji. M02 sticker. M03 GIF. M05 gallery video. M06 camera photo. M07 voice note. M08 file. M09 location. M10 test contact card. M11 reply. M12 forward to the same contact. M04 gallery photo comes last in 02 and immediately before the two calls in 05.

Set up a dedicated contact card with the owner's consent using launcher 20 or `python3 tools/configure_card.py`. On this WeChat build, the card picker returned no matches for the current chat partner. Keep the approved card alias and displayed nickname separate from the only message recipient. The private configuration remains on the Mac. A run of 02 or 05 contacts a real recipient. Confirm the devices and conversation before starting. The final confirmation applies to one run only. [Receipt criteria and supervised runs](docs/消息套件验收.md) cover all twelve items. A second option is [the terminal helper](docs/原生消息确认.md). [fixtures](docs/素材准备.md) · [actions](docs/消息动作.md) · [receipt checks](docs/消息断言.md).

1. From this checkout run `python3 tools/prepare_assets.py` to validate the three dedicated fixtures. With device-owner permission, use `--install` once on A, grant add-only Photos access and run `--check` to verify the app receipt and the document. On the lab iPhone 15 Pro we signed and installed the helper, confirmed the Photos import receipt against all three fixture digests and checked the file contents. On each new phone, separately validate WeChat picker access and delivery. The helper is an independent signed iOS application. Its source is under tools/asset_app. No gallery indexes are used.
2. For the terminal option, with the two phones at Me and one consenting test contact, run `python3 tools/authorize_messages.py` in the terminal. Check the recipient, keep the terminal open and click Run on 02 in the original Sonic client within 120 seconds of confirmation. Review the four fixture labels and consent for one real run. Prepare a dedicated camera target and voice environment. The first-use prompt handler accepts only scoped camera, microphone and one-time location choices after operator confirmation. Photos and address book access require user selection of test items only. Unexpected prompts stop the run.
3. The script rechecks the case list and scripts, bound sender, paired account names, report ID, step order and active operator. M01 searches by contact name, then each case checks both chat headers, the empty inputs and stable pre-send snapshots. The irreversible attempt is marked before a send. No automatic replay is allowed. Only two stable, fresh, typed matches on A and B complete an item. Every item has an independent decision in the Sonic step log. M11 quotes M01. M12 forwards the new reply back to the same contact.
4. In #42, WeChat exposed the voice duration as `3''` and added an unplayed flag on B. The parser missed the two ASCII apostrophes. After the fix, two read-only checks on each phone confirmed a 3 s note after the photo. We kept #42 failed and did not replay the send. The regression tests reject malformed durations, unequal lengths and call records.
5. To check three consecutive independent passes of 02, run `python3 tools/acceptance.py`. Only supervised runs of 02 qualify. Each run must have all 12 results and both devices must finish the cleanup checks. The combined demonstration has a separate report history.

## From Run to result

The local Run guard checks for an active report or occupied device before submission and checks the USB bindings and drivers for the five lab suites. The 02 dialog runs locally before any launch. The 04 and 05 dialogs also run before dispatch. TestSuitesController.runSuite loads the selected suite. TestSuitesServiceImpl selects devices, resolves cases, steps, referenced elements and global parameters, creates a result and sends a suite payload to TransportWorker. The server routes it to the registered Agent over WebSocket. TransportClient handles the suite message and runs TestNG jobs per device. IOSTestTaskBootThread starts WDA through SibTool. IOSRunStepThread dispatches the steps and IOSStepHandler resolves the selector, parameter values and assertion. Android uses UIAutomator2. iOS uses XCTest via WebDriverAgent. Python steps get the current session, device, parameters and driver address. Logs and statuses travel back via the Agent transport. UploadTools sends screenshots to the folder service. The server stores results and file references, and the web client presents the report.

## Debugging

A real failure during setup was “Settings main sections not found”. WeChat 8.0.81.35 displayed 账号安全 and 通知 where an older case expected 账号与安全 and 新消息通知. 通用 was a section heading. 多语言 was under 界面与显示. I checked the hierarchy and corrected the shared locators instead of increasing the timeout.

D01 is an archived drill. Running tools/debug_example.py deliberately recreates the practice case and runs a debug session. In Sonic step debugging, replace only its locator 通知 with 新消息通知. Inspect the failed assertion, screenshot and Agent log. Restore 通知. The same check then succeeds. A reachable WDA with the wrong label indicates a case defect. Lost USB, a locked screen or connection reset indicate an infrastructure problem. For an app bug reproduce the same flow manually in the same version and compare it with the agreed requirement.

The optional [Java IDE setup](docs/DEBUG.md) is separate from the server install. The lab Agent has been stopped at IOSStepHandler.java line 685 using JDB. It is the point immediately before findEle. hasEle=false is the initial value at this line. Use the isolated VS Code workspace from tools/agent-ide.py to attach to 127.0.0.1 port 19849. For the requested IDE launch, first stop only the lab Agent with lab.py stop-agent, select Launch · Sonic Lab, set that breakpoint and start debugging. Resume promptly after inspecting selector, pathValue and expect. Stop that IDE process before starting the background Agent again. The VS Code Java debugger also launched the isolated Agent directly, stopped in isExistEle on line 685, inspected the actual selector, pathValue and expect values, and continued D01 to final status 1. See [the recorded events](docs/ide-breakpoint.txt). The check used an isolated VS Code extension test host with a dedicated data directory. No global IDE settings were changed. For a manual run use the normal workspace, choose the Launch configuration and run tools/debug_example.py after the lab has recognized A. The relevant log for both launch modes is lab/agent/logs/sonic-agent.log. Do not share raw logs or identifiers.

Other setup issues included a missing stepType when resaving a shared step, fixed by including id, stepType and text. Device signing needed local trust. For B, host include paths entered the iPhone build. A fresh derived-data directory and clearing CPATH and LIBRARY_PATH fixed the build. Large contact lists caused XCTest snapshot failures. The preview locates the search header using an in-memory image region, then scopes the filtered results to the Contacts group. The two iOS layouts differ in how they group the heading and result. The preview checks the exact peer and lower toolbar before opening the menu.

## Bubble sort

[Beginner walkthrough](docs/Python冒泡排序逐行讲解.md) · [Interactive example](lesson/bubble_sort_start.py) · [Implementation](bubble_sort.py) · [Run from PyCharm](demo_bubble_sort.py)

From this repository root run

```sh
python3 lesson/bubble_sort_start.py
python3 demo_bubble_sort.py
python3 run_sort_tests.py
python3 -m unittest discover -s tests -p "test_sort.py" -v
python3 bubble_sort.py --practice 4 2 3 1
python3 bubble_sort.py --trace 4 -2 4 1
python3 bubble_sort.py --desc 4 -2 4 1
python3 bubble_sort.py --objects --trace
python3 -m unittest discover -s tests -v
```

The algorithm compares adjacent keys, swaps only strict inversions and shortens the unsorted range by one after each pass. Equal keys keep their original order. A pass with no swaps ends the run. For [4, -2, 4, 1], the first pass ends at [-2, 4, 1, 4], then [-2, 1, 4, 4]. A final unchanged pass stops the sort. Six comparisons and three swaps. Ascending and descending both accept a key function. Best time O(n), average and worst O(n²), with O(1) auxiliary space for in-place sorting and constant-time keys. The optional trace prints snapshots. Tests cover every required input plus both directions and stable object sorting.

## Contacts, fixtures and live extensions

Use the bundled synthetic sticker and GIF. Install them with `python3 tools/prepare_assets.py --install-stickers` and verify with `python3 tools/prepare_assets.py --check-stickers`. Add the two imported robots to WeChat's personal stickers once. The iOS helper can populate Photos but cannot register stickers in WeChat. Do not select a recent item by position. Review the [fixture guide](docs/素材准备.md) before live use.

The approved public landmark is 南京南站. The card belongs to a separately consenting test account. No other conversation is used. Check what the camera sees and what the microphone could record. For calls, B checks the expected caller and call mode before accepting. A aims to hang up about 15 seconds after connection. Keep both human owners available. An uncertain send or call must be reconciled before a new run.

Troubleshooting resources include the [locator exercise](docs/我在Sonic写第一条用例.md), [USB preview](docs/独立投屏.md) and [recording instructions](docs/原生录屏.md). Keep any recording on the owner's computer and get permission for any external sharing. The repository contains no recorded device footage.
