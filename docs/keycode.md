# Android KeyEvent keycode 对照表

[← 返回项目首页](../README.md)

直接从本机 SDK 的 `platforms/android-36/android.jar` 里 `android.view.KeyEvent` 常量池提取，共 338 个，数值和常量名未经人工改动；中文说明只给常用项，其余留空。

面板底部的「常用键值表」按钮会打开一个弹窗，里面是本表常用项的快捷入口，点数字即可发送，等价于 `adb shell input keyevent <数字>`。


## 调试 TV 应用常用

| 值 | 常量 | 作用 |
| ---: | --- | --- |
| 3 | `HOME` | 主页 Home |
| 4 | `BACK` | 返回 Back |
| 19 | `DPAD_UP` | 方向上 |
| 20 | `DPAD_DOWN` | 方向下 |
| 21 | `DPAD_LEFT` | 方向左 |
| 22 | `DPAD_RIGHT` | 方向右 |
| 23 | `DPAD_CENTER` | 确认 / OK |
| 24 | `VOLUME_UP` | 音量 + |
| 25 | `VOLUME_DOWN` | 音量 − |
| 164 | `VOLUME_MUTE` | 静音（遥控器静音键） |
| 26 | `POWER` | 电源 |
| 66 | `ENTER` | 回车 Enter |
| 67 | `DEL` | 删除 Backspace |
| 82 | `MENU` | 菜单 Menu |
| 84 | `SEARCH` | 搜索 Search |
| 85 | `MEDIA_PLAY_PAUSE` | 播放 / 暂停 |
| 86 | `MEDIA_STOP` | 停止 |
| 87 | `MEDIA_NEXT` | 下一个 / 下一集 |
| 88 | `MEDIA_PREVIOUS` | 上一个 / 上一集 |
| 89 | `MEDIA_REWIND` | 快退 |
| 90 | `MEDIA_FAST_FORWARD` | 快进 |
| 126 | `MEDIA_PLAY` | 播放 |
| 127 | `MEDIA_PAUSE` | 暂停 |
| 165 | `INFO` | 信息 INFO |
| 166 | `CHANNEL_UP` | 频道 + |
| 167 | `CHANNEL_DOWN` | 频道 − |
| 176 | `SETTINGS` | 设置 |
| 177 | `TV_POWER` | 电视电源 |
| 178 | `TV_INPUT` | 电视信号源 |
| 175 | `CAPTIONS` | 字幕 CC |
| 172 | `GUIDE` | 节目指南 |
| 183 | `PROG_RED` | 红色键 |
| 184 | `PROG_GREEN` | 绿色键 |
| 185 | `PROG_YELLOW` | 黄色键 |
| 186 | `PROG_BLUE` | 蓝色键 |
| 187 | `APP_SWITCH` | 最近任务 |
| 312 | `RECENT_APPS` | 最近应用 |
| 284 | `ALL_APPS` | 所有应用 |
| 231 | `VOICE_ASSIST` | 语音助手 |
| 285 | `REFRESH` | 刷新 |
| 278 | `COPY` | 复制 |
| 279 | `PASTE` | 粘贴 |

## 全量表（按数值升序）

| 值 | 常量 | 值 | 常量 |
| ---: | --- | ---: | --- |
| 0 | `UNKNOWN` | 169 | `ZOOM_OUT` |
| 1 | `SOFT_LEFT` | 170 | `TV` |
| 2 | `SOFT_RIGHT` | 171 | `WINDOW` |
| 3 | `HOME` | 172 | `GUIDE` |
| 4 | `BACK` | 173 | `DVR` |
| 5 | `CALL` | 174 | `BOOKMARK` |
| 6 | `ENDCALL` | 175 | `CAPTIONS` |
| 7 | `0` | 176 | `SETTINGS` |
| 8 | `1` | 177 | `TV_POWER` |
| 9 | `2` | 178 | `TV_INPUT` |
| 10 | `3` | 179 | `STB_POWER` |
| 11 | `4` | 180 | `STB_INPUT` |
| 12 | `5` | 181 | `AVR_POWER` |
| 13 | `6` | 182 | `AVR_INPUT` |
| 14 | `7` | 183 | `PROG_RED` |
| 15 | `8` | 184 | `PROG_GREEN` |
| 16 | `9` | 185 | `PROG_YELLOW` |
| 17 | `STAR` | 186 | `PROG_BLUE` |
| 18 | `POUND` | 187 | `APP_SWITCH` |
| 19 | `DPAD_UP` | 188 | `BUTTON_1` |
| 20 | `DPAD_DOWN` | 189 | `BUTTON_2` |
| 21 | `DPAD_LEFT` | 190 | `BUTTON_3` |
| 22 | `DPAD_RIGHT` | 191 | `BUTTON_4` |
| 23 | `DPAD_CENTER` | 192 | `BUTTON_5` |
| 24 | `VOLUME_UP` | 193 | `BUTTON_6` |
| 25 | `VOLUME_DOWN` | 194 | `BUTTON_7` |
| 26 | `POWER` | 195 | `BUTTON_8` |
| 27 | `CAMERA` | 196 | `BUTTON_9` |
| 28 | `CLEAR` | 197 | `BUTTON_10` |
| 29 | `A` | 198 | `BUTTON_11` |
| 30 | `B` | 199 | `BUTTON_12` |
| 31 | `C` | 200 | `BUTTON_13` |
| 32 | `D` | 201 | `BUTTON_14` |
| 33 | `E` | 202 | `BUTTON_15` |
| 34 | `F` | 203 | `BUTTON_16` |
| 35 | `G` | 204 | `LANGUAGE_SWITCH` |
| 36 | `H` | 205 | `MANNER_MODE` |
| 37 | `I` | 206 | `3D_MODE` |
| 38 | `J` | 207 | `CONTACTS` |
| 39 | `K` | 208 | `CALENDAR` |
| 40 | `L` | 209 | `MUSIC` |
| 41 | `M` | 210 | `CALCULATOR` |
| 42 | `N` | 211 | `ZENKAKU_HANKAKU` |
| 43 | `O` | 212 | `EISU` |
| 44 | `P` | 213 | `MUHENKAN` |
| 45 | `Q` | 214 | `HENKAN` |
| 46 | `R` | 215 | `KATAKANA_HIRAGANA` |
| 47 | `S` | 216 | `YEN` |
| 48 | `T` | 217 | `RO` |
| 49 | `U` | 218 | `KANA` |
| 50 | `V` | 219 | `ASSIST` |
| 51 | `W` | 220 | `BRIGHTNESS_DOWN` |
| 52 | `X` | 221 | `BRIGHTNESS_UP` |
| 53 | `Y` | 222 | `MEDIA_AUDIO_TRACK` |
| 54 | `Z` | 223 | `SLEEP` |
| 55 | `COMMA` | 224 | `WAKEUP` |
| 56 | `PERIOD` | 225 | `PAIRING` |
| 57 | `ALT_LEFT` | 226 | `MEDIA_TOP_MENU` |
| 58 | `ALT_RIGHT` | 227 | `11` |
| 59 | `SHIFT_LEFT` | 228 | `12` |
| 60 | `SHIFT_RIGHT` | 229 | `LAST_CHANNEL` |
| 61 | `TAB` | 230 | `TV_DATA_SERVICE` |
| 62 | `SPACE` | 231 | `VOICE_ASSIST` |
| 63 | `SYM` | 232 | `TV_RADIO_SERVICE` |
| 64 | `EXPLORER` | 233 | `TV_TELETEXT` |
| 65 | `ENVELOPE` | 234 | `TV_NUMBER_ENTRY` |
| 66 | `ENTER` | 235 | `TV_TERRESTRIAL_ANALOG` |
| 67 | `DEL` | 236 | `TV_TERRESTRIAL_DIGITAL` |
| 68 | `GRAVE` | 237 | `TV_SATELLITE` |
| 69 | `MINUS` | 238 | `TV_SATELLITE_BS` |
| 70 | `EQUALS` | 239 | `TV_SATELLITE_CS` |
| 71 | `LEFT_BRACKET` | 240 | `TV_SATELLITE_SERVICE` |
| 72 | `RIGHT_BRACKET` | 241 | `TV_NETWORK` |
| 73 | `BACKSLASH` | 242 | `TV_ANTENNA_CABLE` |
| 74 | `SEMICOLON` | 243 | `TV_INPUT_HDMI_1` |
| 75 | `APOSTROPHE` | 244 | `TV_INPUT_HDMI_2` |
| 76 | `SLASH` | 245 | `TV_INPUT_HDMI_3` |
| 77 | `AT` | 246 | `TV_INPUT_HDMI_4` |
| 78 | `NUM` | 247 | `TV_INPUT_COMPOSITE_1` |
| 79 | `HEADSETHOOK` | 248 | `TV_INPUT_COMPOSITE_2` |
| 80 | `FOCUS` | 249 | `TV_INPUT_COMPONENT_1` |
| 81 | `PLUS` | 250 | `TV_INPUT_COMPONENT_2` |
| 82 | `MENU` | 251 | `TV_INPUT_VGA_1` |
| 83 | `NOTIFICATION` | 252 | `TV_AUDIO_DESCRIPTION` |
| 84 | `SEARCH` | 253 | `TV_AUDIO_DESCRIPTION_MIX_UP` |
| 85 | `MEDIA_PLAY_PAUSE` | 254 | `TV_AUDIO_DESCRIPTION_MIX_DOWN` |
| 86 | `MEDIA_STOP` | 255 | `TV_ZOOM_MODE` |
| 87 | `MEDIA_NEXT` | 256 | `TV_CONTENTS_MENU` |
| 88 | `MEDIA_PREVIOUS` | 257 | `TV_MEDIA_CONTEXT_MENU` |
| 89 | `MEDIA_REWIND` | 258 | `TV_TIMER_PROGRAMMING` |
| 90 | `MEDIA_FAST_FORWARD` | 259 | `HELP` |
| 91 | `MUTE` | 260 | `NAVIGATE_PREVIOUS` |
| 92 | `PAGE_UP` | 261 | `NAVIGATE_NEXT` |
| 93 | `PAGE_DOWN` | 262 | `NAVIGATE_IN` |
| 94 | `PICTSYMBOLS` | 263 | `NAVIGATE_OUT` |
| 95 | `SWITCH_CHARSET` | 264 | `STEM_PRIMARY` |
| 96 | `BUTTON_A` | 265 | `STEM_1` |
| 97 | `BUTTON_B` | 266 | `STEM_2` |
| 98 | `BUTTON_C` | 267 | `STEM_3` |
| 99 | `BUTTON_X` | 268 | `DPAD_UP_LEFT` |
| 100 | `BUTTON_Y` | 269 | `DPAD_DOWN_LEFT` |
| 101 | `BUTTON_Z` | 270 | `DPAD_UP_RIGHT` |
| 102 | `BUTTON_L1` | 271 | `DPAD_DOWN_RIGHT` |
| 103 | `BUTTON_R1` | 272 | `MEDIA_SKIP_FORWARD` |
| 104 | `BUTTON_L2` | 273 | `MEDIA_SKIP_BACKWARD` |
| 105 | `BUTTON_R2` | 274 | `MEDIA_STEP_FORWARD` |
| 106 | `BUTTON_THUMBL` | 275 | `MEDIA_STEP_BACKWARD` |
| 107 | `BUTTON_THUMBR` | 276 | `SOFT_SLEEP` |
| 108 | `BUTTON_START` | 277 | `CUT` |
| 109 | `BUTTON_SELECT` | 278 | `COPY` |
| 110 | `BUTTON_MODE` | 279 | `PASTE` |
| 111 | `ESCAPE` | 280 | `SYSTEM_NAVIGATION_UP` |
| 112 | `FORWARD_DEL` | 281 | `SYSTEM_NAVIGATION_DOWN` |
| 113 | `CTRL_LEFT` | 282 | `SYSTEM_NAVIGATION_LEFT` |
| 114 | `CTRL_RIGHT` | 283 | `SYSTEM_NAVIGATION_RIGHT` |
| 115 | `CAPS_LOCK` | 284 | `ALL_APPS` |
| 116 | `SCROLL_LOCK` | 285 | `REFRESH` |
| 117 | `META_LEFT` | 286 | `THUMBS_UP` |
| 118 | `META_RIGHT` | 287 | `THUMBS_DOWN` |
| 119 | `FUNCTION` | 288 | `PROFILE_SWITCH` |
| 120 | `SYSRQ` | 289 | `VIDEO_APP_1` |
| 121 | `BREAK` | 290 | `VIDEO_APP_2` |
| 122 | `MOVE_HOME` | 291 | `VIDEO_APP_3` |
| 123 | `MOVE_END` | 292 | `VIDEO_APP_4` |
| 124 | `INSERT` | 293 | `VIDEO_APP_5` |
| 125 | `FORWARD` | 294 | `VIDEO_APP_6` |
| 126 | `MEDIA_PLAY` | 295 | `VIDEO_APP_7` |
| 127 | `MEDIA_PAUSE` | 296 | `VIDEO_APP_8` |
| 128 | `MEDIA_CLOSE` | 297 | `FEATURED_APP_1` |
| 129 | `MEDIA_EJECT` | 298 | `FEATURED_APP_2` |
| 130 | `MEDIA_RECORD` | 299 | `FEATURED_APP_3` |
| 131 | `F1` | 300 | `FEATURED_APP_4` |
| 132 | `F2` | 301 | `DEMO_APP_1` |
| 133 | `F3` | 302 | `DEMO_APP_2` |
| 134 | `F4` | 303 | `DEMO_APP_3` |
| 135 | `F5` | 304 | `DEMO_APP_4` |
| 136 | `F6` | 305 | `KEYBOARD_BACKLIGHT_DOWN` |
| 137 | `F7` | 306 | `KEYBOARD_BACKLIGHT_UP` |
| 138 | `F8` | 307 | `KEYBOARD_BACKLIGHT_TOGGLE` |
| 139 | `F9` | 308 | `STYLUS_BUTTON_PRIMARY` |
| 140 | `F10` | 309 | `STYLUS_BUTTON_SECONDARY` |
| 141 | `F11` | 310 | `STYLUS_BUTTON_TERTIARY` |
| 142 | `F12` | 311 | `STYLUS_BUTTON_TAIL` |
| 143 | `NUM_LOCK` | 312 | `RECENT_APPS` |
| 144 | `NUMPAD_0` | 313 | `MACRO_1` |
| 145 | `NUMPAD_1` | 314 | `MACRO_2` |
| 146 | `NUMPAD_2` | 315 | `MACRO_3` |
| 147 | `NUMPAD_3` | 316 | `MACRO_4` |
| 148 | `NUMPAD_4` | 317 | `EMOJI_PICKER` |
| 149 | `NUMPAD_5` | 318 | `SCREENSHOT` |
| 150 | `NUMPAD_6` | 319 | `DICTATE` |
| 151 | `NUMPAD_7` | 320 | `NEW` |
| 152 | `NUMPAD_8` | 321 | `CLOSE` |
| 153 | `NUMPAD_9` | 322 | `DO_NOT_DISTURB` |
| 154 | `NUMPAD_DIVIDE` | 323 | `PRINT` |
| 155 | `NUMPAD_MULTIPLY` | 324 | `LOCK` |
| 156 | `NUMPAD_SUBTRACT` | 325 | `FULLSCREEN` |
| 157 | `NUMPAD_ADD` | 326 | `F13` |
| 158 | `NUMPAD_DOT` | 327 | `F14` |
| 159 | `NUMPAD_COMMA` | 328 | `F15` |
| 160 | `NUMPAD_ENTER` | 329 | `F16` |
| 161 | `NUMPAD_EQUALS` | 330 | `F17` |
| 162 | `NUMPAD_LEFT_PAREN` | 331 | `F18` |
| 163 | `NUMPAD_RIGHT_PAREN` | 332 | `F19` |
| 164 | `VOLUME_MUTE` | 333 | `F20` |
| 165 | `INFO` | 334 | `F21` |
| 166 | `CHANNEL_UP` | 335 | `F22` |
| 167 | `CHANNEL_DOWN` | 336 | `F23` |
| 168 | `ZOOM_IN` | 337 | `F24` |

## 几个容易踩的点

- `DPAD_CENTER(23)` 才是遥控器的「确认」，`ENTER(66)` 是普通回车，不少 TV app 只认前者。
- `MUTE(91)` 是麦克风静音，遥控器上那个静音键是 `VOLUME_MUTE(164)`。
- 0–337 连续无缺号，共 338 个，全表就是 Android 的完整 keycode 空间。
- adb 注入的按键 source 是键盘而不是遥控器，app 里用 `event.getSource()` 判断遥控器的地方会走 else 分支。
