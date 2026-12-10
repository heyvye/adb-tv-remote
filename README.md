# 安卓 ADB 电视遥控器

**用电脑通过 ADB 遥控安卓手机和安卓 TV —— 主要为了解决「在安卓手机上调试、测试 Android TV 应用」时没有遥控器的痛点。**

零第三方依赖，只需要 Python 3.8+ 和 Android SDK 里的 `adb`。界面跑在浏览器里，Windows / macOS / Linux 都能用。

![安卓 ADB 电视遥控器主界面（深色主题）](docs/images/panel-dark.png)

## 为什么做这个

调试 TV 应用时，手机或盒子上跑的是为遥控器设计的应用，焦点、确认、返回都依赖特定的 keycode。但实际开发里经常遇到：

- 手边没有实体遥控器，或者遥控器和电脑隔了半个房间；
- 用 scrcpy 的电脑键盘注入时，回车是 `KEYCODE_ENTER(66)`，而真遥控器发的是 `KEYCODE_DPAD_CENTER(23)`，很多 TV app 的焦点逻辑只认后者；
- 列表很长，需要连续按方向键翻很多屏；
- 想知道按键到底送到了哪个页面。

这个工具把遥控器面板做成一个网页：后端是一段 Python 标准库代码，调用 `adb shell input keyevent` 发按键；前端提供方向键、确认、返回、音量、常用 keycode 表、长按连发和实时日志。

## 它能做什么

- **遥控器按键**：方向键 + OK，返回 / 菜单 / 主页，静音 / 音量 − / 音量 +。OK 发的是 `KEYCODE_DPAD_CENTER(23)`，和真实遥控器一致。
- **长按连发**：按住方向键、返回键或音量键超过 380ms 后自动连发，间隔可从预设的 60–600ms 档位中选择，用来快速翻列表、连退几级、连续调音量。OK、菜单、主页、静音是一次性按键，不连发。
- **设备状态**：实时显示机型、Android 版本、设备序列号、ADB 原始状态和当前前台 Activity，方便确认按键落在哪个页面。设备下拉框中，正常设备显示绿色 USB / 蓝色 WiFi，异常设备仍是 USB / WiFi 字样但变成红色；`device`、`unauthorized` 等原始状态写在左侧设备状态卡片里。
- **常用键值表**：内置 40 个 TV 常用 keycode，点数字直接发送且弹窗不关闭，方便连续对比不同按键。完整的 338 个见 [keycode 对照表](docs/keycode.md)。
- **操作日志**：每条记录带实际耗时，能直观看到 adb 注入的延迟。
- **电脑键盘映射**：方向键、Enter、Backspace、Esc、H / M / X、+/− 都能直接按。
- **深浅主题**：主题和连发间隔会保存在浏览器本地。

## 界面截图

深色主题主界面：

![深色主题主界面](docs/images/panel-dark.png)

浅色主题：

![浅色主题主界面](docs/images/panel-light.png)

常用键值表弹窗：

![常用键值表弹窗](docs/images/key-table.png)

设备下拉与状态卡片（正常 USB 绿色 / WiFi 蓝色，异常时对应徽标变红）：

![设备列表与状态标识](docs/images/device-menu.png)

> 截图中的设备型号、Activity 和日志为演示数据，界面与交互为实际效果。

## 快速开始

1. 手机或盒子开启 **USB 调试**，用数据线连上电脑，`adb devices` 能看到设备。
2. 启动服务（按系统选一个）：
   - Windows：双击 `start.bat`
   - macOS / Linux：`./start.sh`（首次先 `chmod +x start.sh`），或直接 `python3 tv_remote.py`
3. 浏览器会自动打开 `http://127.0.0.1:8765/`。

无线调试也可以：先执行 `adb connect <设备IP>:<端口>`，面板会自动识别。

### 典型调试流程：在安卓手机上测试 TV APP

1. 用 USB 或无线 ADB 把手机连到电脑，确认 `adb devices` 显示 `device`。
2. 在手机上打开被测 TV 应用，把手机屏幕放在旁边，或用 scrcpy 投到电脑上。
3. 打开遥控台，从顶部下拉框选中设备；左侧「当前 Activity」会显示被测页面。
4. 用方向键移动焦点，用 OK（23）确认，用返回（4）退出 —— 这些 keycode 和真遥控器一致。
5. 遇到长列表就按住方向键连发；需要点冷门按键就打开「常用键值表」直接点数字。

## 电脑键盘映射

面板上每个按键都绑定了电脑键盘上的一个键，按键下方的小方块就是它（方向键太直观，未标注）。

| 按键 | 动作 |
| --- | --- |
| ↑ ↓ ← → | 方向键 |
| Enter | OK（DPAD_CENTER） |
| Backspace / Escape | 返回（Back） |
| H | 主页（Home） |
| M | 菜单（Menu） |
| X | 静音（Volume Mute） |
| + 或 = | 音量 + |
| - 或 _ | 音量 − |

操作设备下拉框或连发间隔菜单时不会触发快捷键。界面上没有的键（电源、设置等）不发。

## 命令行参数

```bash
python tv_remote.py --port 9000        # 换端口（被占用时会自动向后找）
python tv_remote.py --no-browser       # 不自动打开浏览器
python tv_remote.py --adb "D:\path\to\adb.exe"   # 手动指定 adb 路径
python tv_remote.py --host 0.0.0.0     # 让同网段的其他设备也能访问
```

`adb` 的查找顺序：`--adb` 参数 → `ADB_PATH` 环境变量 → `ANDROID_HOME` / `ANDROID_SDK_ROOT` 下的 `platform-tools` → 各平台默认 SDK 位置 → 系统 `PATH`。一般装过 Android SDK 就不用配置。

**注意**：`--host 0.0.0.0` 会把遥控服务暴露到整个局域网，且接口没有鉴权，同网段任何设备都能往你的设备发按键。请只在可信网络中使用，用完改回默认的 `127.0.0.1`。

## 项目结构

```text
adb-tv-remote/
├── tv_remote.py        # 后端：标准库 HTTP 服务 + adb 调用
├── ui.html             # 前端：单文件界面，改完刷新浏览器即生效
├── start.bat           # Windows 启动脚本
├── start.sh            # macOS / Linux 启动脚本
├── docs/
│   ├── keycode.md      # 完整 338 个 Android keycode 对照表
│   └── images/         # README 中的界面截图
├── LICENSE             # GPL-3.0 协议
└── README.md
```

## 已知限制

- **注入来源是 KEYBOARD，不是 DPAD。** `adb shell input keyevent` 发出的 `KeyEvent` 中 `event.getSource()` 是 `SOURCE_KEYBOARD`。如果 app 里有 `if (event.source and InputDevice.SOURCE_DPAD)` 之类的判断会收不到。建议只判断 keyCode，并同时兼容 `DPAD_CENTER` 和 `ENTER`（真遥控器是 23，很多外接键盘和 scrcpy 是 66）。
- **单次注入约 150–200ms。** 主要开销是每次都要在手机上拉起一个 `input` 进程。连发时会在一次 adb 调用里批量发送，边际成本很低，所以长按连发是顺的。
- **长按是连发模拟，不是真正按住不放。** `input keyevent` 只发一次完整的按下 + 抬起，无法保持 `ACTION_DOWN`。依赖 `onKeyDown` 的 `repeatCount` 判断长按的播放器触发不到，建议改用 `onKeyLongPress` 或监听多次 `onKeyDown`。
- **面板不显示画面。** 它只负责发按键；画面请用手机实体屏幕或 scrcpy 查看，两者可以同时开，互不冲突。

## 和 scrcpy 配合

两者分工正好互补：

- **scrcpy**：看流畅画面，用电脑键盘走焦点；但它的回车是 `KEYCODE_ENTER(66)`、Esc 是 `KEYCODE_ESCAPE(111)`，对不上遥控器。
- **安卓 ADB 电视遥控器**：发精确的遥控器 keycode（`23` 确认、`4` 返回），并提供长按连发。

常见做法是 scrcpy 窗口看画面，旁边开着这个面板补 OK 和返回。

## 协议

GPL-3.0，详见 [LICENSE](LICENSE)。
