#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
安卓 ADB 电视遥控器 —— 通过 ADB 在电脑上模拟 Android TV 遥控器。

面向场景：在手机 / 电视盒子上调试 Android TV 应用，需要方向键、确认、返回等
遥控器交互，但没有实体遥控器可用。

零第三方依赖，只用 Python 标准库。

用法:
    python tv_remote.py                  # 默认 8765 端口并自动打开浏览器
    python tv_remote.py --port 9000      # 指定端口
    python tv_remote.py --no-browser     # 不自动打开浏览器
    python tv_remote.py --adb "C:\\path\\to\\adb.exe"
"""

import argparse
import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import webbrowser
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
NO_WINDOW = 0x08000000 if os.name == "nt" else 0

ADB = None
APP_VERSION = "1.1.0"
MAX_APK_BYTES = 2 * 1024 * 1024 * 1024
INSTALL_TIMEOUT = 600
UPLOAD_TIMEOUT = 120
APK_CONTENT_TYPES = (
    "application/vnd.android.package-archive",
    "application/octet-stream",
)


# --------------------------------------------------------------------------
# adb 基础
# --------------------------------------------------------------------------

def find_adb(explicit=None):
    """按优先级查找 adb：显式参数 > ADB_PATH 环境变量 > SDK 常见位置 > PATH。"""
    if explicit:
        return explicit if Path(explicit).exists() else None
    env = os.environ.get("ADB_PATH")
    if env and Path(env).exists():
        return env

    name = "adb.exe" if os.name == "nt" else "adb"
    candidates = []

    # 环境变量指向的 SDK
    for key in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        root = os.environ.get(key)
        if root:
            candidates.append(Path(root) / "platform-tools" / name)

    # 各平台默认安装位置
    home = Path.home()
    if os.name == "nt":
        local = os.environ.get("LOCALAPPDATA")
        if local:
            candidates.append(Path(local) / "Android" / "Sdk" / "platform-tools" / "adb.exe")
        candidates.append(Path("C:/Android/platform-tools/adb.exe"))
        candidates.append(Path("D:/Android/platform-tools/adb.exe"))
    else:
        candidates.extend([
            home / "Library" / "Android" / "sdk" / "platform-tools" / name,  # macOS
            home / "Android" / "Sdk" / "platform-tools" / name,              # Linux
            home / "Android" / "sdk" / "platform-tools" / name,
            Path("/opt/homebrew/bin/adb"),
            Path("/usr/local/bin/adb"),
            Path("/usr/bin/adb"),
        ])

    for path in candidates:
        if path.exists():
            return str(path)

    return shutil.which("adb")


def run_adb(args, serial=None, timeout=20):
    """执行 adb 命令，返回 (returncode, stdout_bytes, stderr_bytes)。"""
    if not ADB:
        raise RuntimeError("未找到 adb，请安装 Android SDK platform-tools 或用 --adb 指定")
    cmd = [ADB]
    if serial:
        cmd.extend(["-s", serial])
    cmd.extend(args)
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            creationflags=NO_WINDOW,
        )
    except subprocess.TimeoutExpired:
        return 1, b"", b"adb timeout"
    return proc.returncode, proc.stdout, proc.stderr


IP_SERIAL = re.compile(r"^(?:\[[0-9a-fA-F:]+\]|[\w.-]+):\d+$")
HOSTNAME_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?$")
DISCOVERY_TYPES = ("_adb._tcp", "_adb-tls-connect._tcp")


def device_link(serial, fields):
    """只有 IP:端口 / TLS 序列号才算网络调试；Windows adb 通常不输出 usb: 字段，其余默认 USB。"""
    if IP_SERIAL.match(serial) or "adb-tls-connect" in serial:
        return "wifi"
    return "usb"


def normalize_connect_addr(value):
    """校验并规范化网络 adb 地址（IP/主机名:端口），非法返回空字符串。"""
    if not isinstance(value, str):
        return ""
    value = value.strip()
    if value.startswith("["):
        host, sep, rest = value[1:].partition("]")
        if not sep or not rest.startswith(":"):
            return ""
        port_s = rest[1:]
        try:
            ip = ipaddress.IPv6Address(host)
        except ValueError:
            return ""
        host_n = "[" + str(ip) + "]"
    else:
        host, sep, port_s = value.rpartition(":")
        if not sep or not host:
            return ""
        try:
            ip = ipaddress.ip_address(host)
            host_n = "[" + str(ip) + "]" if ip.version == 6 else str(ip)
        except ValueError:
            if not HOSTNAME_RE.match(host) or ".." in host:
                return ""
            host_n = host
    if not port_s.isdigit():
        return ""
    port = int(port_s)
    if not (1 <= port <= 65535):
        return ""
    return host_n + ":" + str(port)


def parse_mdns_services(text):
    """解析 `adb mdns services` 输出，只保留可连接的 adb 服务。"""
    items = []
    seen = set()
    for raw in text.splitlines():
        parts = raw.strip().split()
        if len(parts) < 3:
            continue
        name, stype, raw_addr = parts[0], parts[1].rstrip(".").lower(), parts[2]
        if stype not in DISCOVERY_TYPES:
            continue
        addr = normalize_connect_addr(raw_addr)
        if not addr or addr in seen:
            continue
        seen.add(addr)
        items.append({"addr": addr, "name": name, "type": stype})
    return items


def discover_devices(connected=None):
    """通过 adb mDNS 自动发现局域网内开启无线调试的设备，排除已连接的设备。"""
    try:
        _, out, _ = run_adb(["mdns", "services"], timeout=5)
    except Exception:  # noqa: BLE001
        return []
    items = parse_mdns_services(out.decode("utf-8", "replace"))
    connected = list(connected or ())
    result = []
    for item in items:
        addr, name = item["addr"], item["name"]
        if addr in connected:
            continue
        # 已配对的无线调试设备 serial 可能等于或包含 mDNS 服务名
        if name and any(s == name or s.startswith(name + ".") for s in connected):
            continue
        result.append(item)
    return result


def connect_device(addr):
    """执行 adb connect 连接指定网络设备。"""
    rc, out, err = run_adb(["connect", addr], timeout=12)
    raw = (out + b"\n" + err).decode("utf-8", "replace")
    lines = [line.strip() for line in raw.splitlines() if line.strip() and not line.strip().startswith("*")]
    message = lines[-1] if lines else ""
    low = raw.lower()
    ok = rc == 0 and "connected to" in low and not any(
        word in low for word in ("failed", "cannot", "unable", "refused", "timed out", "no route")
    )
    return {
        "ok": ok,
        "addr": addr,
        "message": message or ("已连接" if ok else "连接失败"),
    }


def is_network_serial(serial):
    """只允许断开网络调试设备（IP:端口或 TLS 序列号），避免误传 USB 序列号或选项。"""
    if not isinstance(serial, str) or not serial:
        return False
    if IP_SERIAL.match(serial):
        return True
    return bool(re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]*adb-tls-connect[A-Za-z0-9._-]*$", serial))


def disconnect_device(serial):
    """执行 adb disconnect 断开指定网络设备。"""
    if not is_network_serial(serial):
        return {"ok": False, "serial": serial or "", "message": "只能断开无线调试设备"}
    rc, out, err = run_adb(["disconnect", serial], timeout=10)
    raw = (out + b"\n" + err).decode("utf-8", "replace")
    lines = [line.strip() for line in raw.splitlines() if line.strip() and not line.strip().startswith("*")]
    message = lines[-1] if lines else ""
    low = raw.lower()
    ok = rc == 0 and "disconnected" in low and not any(
        word in low for word in ("error", "failed", "cannot", "no such device")
    )
    return {
        "ok": ok,
        "serial": serial,
        "message": message or ("已断开" if ok else "断开失败"),
    }


def list_devices():
    _, out, _ = run_adb(["devices", "-l"], timeout=10)
    text = out.decode("utf-8", "replace")
    devices = []
    for line in text.splitlines()[1:]:
        line = line.strip()
        if not line or line.startswith("*"):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        serial, state = parts[0], parts[1]
        model = ""
        for token in parts[2:]:
            if token.startswith("model:"):
                model = token[6:].replace("_", " ")
        devices.append({
            "serial": serial,
            "state": state,
            "model": model,
            "link": device_link(serial, parts[2:]),
        })
    return devices


def send_keys(serial, code, count=1):
    try:
        count = int(count)
    except (TypeError, ValueError):
        count = 1
    count = max(1, min(count, 8))
    code = int(code)
    args = ["shell", "input", "keyevent"]
    args.extend([str(code)] * count)
    t0 = time.monotonic()
    rc, out, err = run_adb(args, serial=serial, timeout=15)
    cost = int((time.monotonic() - t0) * 1000)
    msg = err.decode("utf-8", "replace").strip() or out.decode("utf-8", "replace").strip()
    return {"ok": rc == 0, "ms": cost, "message": msg}


PNG_SIG = b"\x89PNG\r\n\x1a\n"


def take_screenshot(serial):
    """用 adb exec-out 直接取回 PNG 字节，避开 Windows 管道换行符破坏二进制。"""
    t0 = time.monotonic()
    rc, out, err = run_adb(["exec-out", "screencap", "-p"], serial=serial, timeout=15)
    cost = int((time.monotonic() - t0) * 1000)
    if rc == 0 and out.startswith(PNG_SIG):
        return {"ok": True, "png": out, "ms": cost}
    msg = (err.decode("utf-8", "replace") or out.decode("utf-8", "replace")).strip()
    if not msg:
        msg = "截屏失败" if rc != 0 else "截屏返回的不是 PNG 数据"
    return {"ok": False, "ms": cost, "error": msg}


INFO_MARKERS = {
    "__MODEL__": "model",
    "__ANDROID__": "android",
    "__SDK__": "sdk",
    "__FOCUS__": "focus",
}

INFO_CMD = (
    "echo __MODEL__; getprop ro.product.model; "
    "echo __ANDROID__; getprop ro.build.version.release; "
    "echo __SDK__; getprop ro.build.version.sdk; "
    "echo __FOCUS__; dumpsys window | grep -E 'mCurrentFocus|mFocusedApp'; true"
)


def parse_device_info(text, ok=True):
    """按标记分段解析设备信息，避免某个属性为空时后续字段整体错位。"""
    sections = {"model": [], "android": [], "sdk": [], "focus": []}
    current = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line in INFO_MARKERS:
            current = INFO_MARKERS[line]
            continue
        if current:
            sections[current].append(line)
    model = sections["model"][0] if sections["model"] else ""
    android = sections["android"][0] if sections["android"] else ""
    sdk = sections["sdk"][0] if sections["sdk"] else ""
    focus = ""
    for line in sections["focus"]:
        if "mCurrentFocus" in line or "mFocusedApp" in line:
            focus = line
            break
    # mCurrentFocus=Window{abc u0 com.xxx/com.xxx.MainActivity}
    m = re.search(r"([A-Za-z0-9_.]+/[A-Za-z0-9_.$]+)", focus)
    activity = m.group(1) if m else focus
    return {
        "ok": ok,
        "model": model,
        "android": android,
        "sdk": sdk,
        "activity": activity,
        "raw": focus,
    }


def device_info(serial):
    # 必须把整条命令作为单个参数交给 adb shell，否则 adb 拼参数时会把 sh -c 的引号丢掉
    rc, out, _ = run_adb(["shell", INFO_CMD], serial=serial, timeout=20)
    return parse_device_info(out.decode("utf-8", "replace"), ok=rc == 0)


# --------------------------------------------------------------------------
# APK 安装
# --------------------------------------------------------------------------

INSTALL_OPTION_FLAGS = (
    ("replace", "-r"),
    ("downgrade", "-d"),
    ("grant", "-g"),
    ("test", "-t"),
)

APK_ERROR_HINTS = {
    "INSTALL_FAILED_ALREADY_EXISTS": "应用已存在，可勾选「覆盖安装」后重试",
    "INSTALL_FAILED_UPDATE_INCOMPATIBLE": "与设备上已安装版本的签名不一致，需先卸载旧版本",
    "INSTALL_FAILED_VERSION_DOWNGRADE": "版本号低于设备上已安装的版本，可勾选「允许降级」后重试",
    "INSTALL_FAILED_DOWNGRADE": "版本号低于设备上已安装的版本，可勾选「允许降级」后重试",
    "INSTALL_FAILED_INSUFFICIENT_STORAGE": "设备存储空间不足",
    "INSTALL_FAILED_INVALID_APK": "APK 无效或已损坏",
    "INSTALL_FAILED_INVALID_URI": "APK 路径无效",
    "INSTALL_FAILED_NO_MATCHING_ABIS": "设备 CPU 架构与 APK 不匹配",
    "INSTALL_FAILED_USER_RESTRICTED": "设备禁止安装，请检查电视的「未知来源安装」限制",
    "INSTALL_FAILED_VERIFICATION_FAILURE": "系统安装校验未通过",
    "INSTALL_FAILED_TEST_ONLY": "这是 testOnly 测试包，可勾选「允许测试包」后重试",
    "INSTALL_FAILED_CONFLICTING_PROVIDER": "与设备上已有应用存在 ContentProvider 冲突",
    "INSTALL_FAILED_DUPLICATE_PERMISSION": "与设备上已有应用存在重复权限冲突",
    "INSTALL_FAILED_MISSING_SHARED_LIBRARY": "设备缺少 APK 所需的共享库",
    "INSTALL_FAILED_OLDER_SDK": "设备 Android 版本低于 APK 要求",
    "INSTALL_PARSE_FAILED_NO_CERTIFICATES": "APK 未签名",
    "INSTALL_PARSE_FAILED_INCONSISTENT_CERTIFICATES": "APK 签名不一致",
    "INSTALL_PARSE_FAILED_NOT_APK": "文件不是有效的 APK",
    "INSTALL_PARSE_FAILED_BAD_MANIFEST": "APK 的 AndroidManifest.xml 无法解析",
    "INSTALL_CANCELED_BY_USER": "设备上取消了安装",
    "INSTALL_FAILED_ABORTED": "安装被设备中止",
}

INSTALLING_LOCK = threading.Lock()
INSTALLING_SERIALS = set()


def begin_install(serial):
    """占用某台设备的安装名额，同一台设备同时只允许一个安装任务。"""
    with INSTALLING_LOCK:
        if serial in INSTALLING_SERIALS:
            return False
        INSTALLING_SERIALS.add(serial)
        return True


def end_install(serial):
    with INSTALLING_LOCK:
        INSTALLING_SERIALS.discard(serial)


def sanitize_apk_name(value):
    """只保留文件名部分并强制 .apk 后缀，非法返回空字符串。"""
    if not isinstance(value, str):
        return ""
    name = re.split(r"[\\/]", value.strip())[-1]
    name = re.sub(r"[\x00-\x1f\x7f]", "", name).strip()
    if not name.lower().endswith(".apk"):
        return ""
    stem = name[:-4].strip() or "app"
    if len(stem) > 120:
        stem = stem[:120]
    return stem + name[-4:]


def is_valid_apk(path):
    """APK 本质是 ZIP，且必须包含非空的 AndroidManifest.xml。"""
    try:
        with zipfile.ZipFile(path) as zf:
            return zf.getinfo("AndroidManifest.xml").file_size > 0
    except (zipfile.BadZipFile, zipfile.LargeZipFile, OSError, KeyError, ValueError):
        return False


def normalize_install_options(options):
    if not isinstance(options, dict):
        options = {}

    def pick(name, default):
        value = options.get(name, default)
        return value if isinstance(value, bool) else default

    return {
        "replace": pick("replace", True),
        "downgrade": pick("downgrade", False),
        "grant": pick("grant", False),
        "test": pick("test", False),
    }


def install_options_from_query(query):
    """从查询参数读取安装选项；未给出的选项沿用默认值（默认只覆盖安装）。"""
    options = normalize_install_options(None)
    for key in options:
        values = query.get(key)
        if values:
            options[key] = values[0].lower() in ("1", "true", "yes", "on")
    return options


def parse_install_result(rc, out, err):
    """解析 adb install 输出，返回 ok / code / message / detail。"""
    out_text = out.decode("utf-8", "replace").strip()
    err_text = err.decode("utf-8", "replace").strip()
    raw = "\n".join(part for part in (out_text, err_text) if part).strip()
    if rc == 0 and "Success" in raw:
        return {"ok": True, "code": "", "message": "安装成功", "detail": raw}
    if raw.lower() == "adb timeout":
        return {
            "ok": False,
            "code": "TIMEOUT",
            "message": "安装超时（设备可能仍在处理，请检查设备上的安装结果）",
            "detail": raw,
        }
    m = re.search(r"Failure\s*\[([A-Z0-9_]+)(?::\s*([^\]]*))?\]", raw)
    if m:
        code = m.group(1)
        reason = (m.group(2) or "").strip()
        if code in APK_ERROR_HINTS:
            message = APK_ERROR_HINTS[code]
        elif reason:
            message = "安装失败：" + code + "（" + reason + "）"
        else:
            message = "安装失败：" + code
        return {"ok": False, "code": code, "message": message, "detail": raw}
    if rc == 0:
        message = "adb 未返回安装结果"
    else:
        message = raw or "安装失败"
    return {"ok": False, "code": "", "message": message, "detail": raw}


def install_apk(serial, apk_path, options=None):
    opts = normalize_install_options(options)
    args = ["install"]
    for key, flag in INSTALL_OPTION_FLAGS:
        if opts.get(key):
            args.append(flag)
    args.append(str(apk_path))
    t0 = time.monotonic()
    rc, out, err = run_adb(args, serial=serial, timeout=INSTALL_TIMEOUT)
    result = parse_install_result(rc, out, err)
    result["ms"] = int((time.monotonic() - t0) * 1000)
    return result


# --------------------------------------------------------------------------
# 长按连发
# --------------------------------------------------------------------------

class KeyHolder:
    """按住某个键时，按固定节奏持续注入，用于模拟遥控器长按（连续换焦点 / 快进）。"""

    def __init__(self):
        self._lock = threading.Lock()
        self._event = None
        self._thread = None
        self._gen = 0
        self.state = {"active": False}

    def start(self, serial, code, interval_ms):
        code = int(code)
        interval = max(45, min(int(interval_ms), 1500))
        with self._lock:
            old_event = self._event
            self._gen += 1
            gen = self._gen
            event = threading.Event()
            thread = threading.Thread(
                target=self._loop, args=(gen, serial, code, interval, event), daemon=True
            )
            self._event = event
            self._thread = thread
            self.state = {
                "active": True,
                "code": code,
                "interval_ms": interval,
                "serial": serial,
                "count": 0,
            }
            if old_event:
                old_event.set()
            snapshot = dict(self.state)
        thread.start()
        return snapshot

    def stop(self):
        with self._lock:
            event = self._event
            self._gen += 1
            self.state = {"active": False, "count": self.state.get("count", 0)}
            self._event = None
            self._thread = None
        if event:
            event.set()
        return True

    def _loop(self, gen, serial, code, interval_ms, event):
        interval = interval_ms / 1000.0
        t0 = time.monotonic()
        emitted = 0
        while not event.is_set():
            due = int((time.monotonic() - t0) / interval) + 1
            gap = due - emitted
            if gap > 0:
                # 单次 adb 进程里连发多个键的边际成本很低，欠下的量一次补齐（最多 3 个）
                gap = min(gap, 3)
                try:
                    send_keys(serial, code, gap)
                except Exception:  # noqa: BLE001
                    with self._lock:
                        if self._gen == gen and self.state.get("active"):
                            self.state["active"] = False
                    break
                emitted += gap
                with self._lock:
                    if self._gen == gen and self.state.get("active"):
                        self.state["count"] = emitted
            event.wait(0.006)


HOLDER = KeyHolder()


# --------------------------------------------------------------------------
# HTTP 服务
# --------------------------------------------------------------------------

MAX_KEYCODE = 337


def host_header_allowed(value):
    """Host 只允许 localhost / 回环 / IP 字面量，阻止 DNS rebinding。"""
    value = (value or "").strip()
    if not value:
        return False
    if value.startswith("["):
        end = value.find("]")
        if end < 0:
            return False
        host = value[1:end]
        rest = value[end + 1:]
        if rest and not (rest.startswith(":") and rest[1:].isdigit()):
            return False
    elif ":" in value:
        host, _, port = value.rpartition(":")
        if not port.isdigit():
            return False
    else:
        host = value
    host = host.lower()
    if host in ("localhost", "127.0.0.1", "::1"):
        return True
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


class Handler(BaseHTTPRequestHandler):
    server_version = "AndroidAdbTvRemote/" + APP_VERSION
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass

    def _origin_allowed(self):
        host = (self.headers.get("Host") or "").strip()
        if not host_header_allowed(host):
            return False
        origin = self.headers.get("Origin")
        if origin:
            parsed = urllib.parse.urlparse(origin)
            if parsed.scheme not in ("http", "https"):
                return False
            if parsed.netloc.lower() != host.lower():
                return False
        return True

    def _reject(self, status, error):
        self.close_connection = True
        self._json({"ok": False, "error": error}, status)

    def _parse_keycode(self, payload):
        try:
            code = int(payload.get("code"))
        except (TypeError, ValueError):
            self._json({"ok": False, "error": "非法 keycode"}, 400)
            return None
        if not (0 <= code <= MAX_KEYCODE):
            self._json({"ok": False, "error": f"keycode 需在 0~{MAX_KEYCODE}"}, 400)
            return None
        return code

    def _send(self, status, body, ctype="application/json; charset=utf-8", headers=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store, max-age=0")
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, payload, status=200):
        self._send(status, json.dumps(payload, ensure_ascii=False))

    def do_GET(self):
        if not self._origin_allowed():
            self._reject(403, "forbidden")
            return
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)

        if path in ("/", "/index.html"):
            ui = HERE / "ui.html"
            if not ui.exists():
                self._send(500, "缺少 ui.html", "text/plain; charset=utf-8")
                return
            self._send(200, ui.read_bytes(), "text/html; charset=utf-8")
            return

        if path == "/api/ping":
            self._json({
                "ok": bool(ADB),
                "adb": ADB or "",
                "python": sys.version.split()[0],
                "version": APP_VERSION,
            })
            return

        if path == "/api/devices":
            try:
                devices = list_devices()
                discovered = discover_devices([d["serial"] for d in devices])
                self._json({"ok": True, "devices": devices, "discovered": discovered})
            except Exception as exc:  # noqa: BLE001
                self._json({"ok": False, "error": str(exc), "devices": [], "discovered": []})
            return

        if path == "/api/info":
            serial = (query.get("serial") or [""])[0] or self._auto_serial()
            if not serial:
                self._json({"ok": False, "error": "无可用设备"})
                return
            try:
                self._json(device_info(serial))
            except Exception as exc:  # noqa: BLE001
                self._json({"ok": False, "error": str(exc)})
            return

        if path == "/api/shot":
            serial = (query.get("serial") or [""])[0] or self._auto_serial()
            if not serial:
                self._json({"ok": False, "error": "无可用设备"})
                return
            try:
                result = take_screenshot(serial)
            except Exception as exc:  # noqa: BLE001
                result = {"ok": False, "error": str(exc)}
            if not result.get("ok"):
                self._json({"ok": False, "error": result.get("error") or "截屏失败"})
                return
            self._send(200, result["png"], "image/png", {"X-Capture-Ms": str(result["ms"])})
            return

        if path == "/api/hold/state":
            self._json({"ok": True, **HOLDER.state})
            return

        self._send(404, "not found", "text/plain; charset=utf-8")

    def _handle_install(self, parsed, ctype):
        if ctype not in APK_CONTENT_TYPES:
            self._reject(415, "Content-Type 需为 application/vnd.android.package-archive")
            return
        query = urllib.parse.parse_qs(parsed.query)
        serial = ((query.get("serial") or [""])[0] or "").strip()
        if not serial:
            self._reject(400, "缺少设备序列号")
            return
        raw_name = self.headers.get("X-File-Name")
        if raw_name:
            name = sanitize_apk_name(urllib.parse.unquote(raw_name))
            if not name:
                self._reject(400, "APK 文件名无效或不是 .apk 文件")
                return
        else:
            name = "app.apk"

        raw_length = self.headers.get("Content-Length")
        if raw_length is None:
            self._reject(411, "缺少 Content-Length")
            return
        try:
            length = int(raw_length)
        except (TypeError, ValueError):
            self._reject(400, "Content-Length 无效")
            return
        if length <= 0:
            self._reject(400, "APK 文件为空")
            return
        if length > MAX_APK_BYTES:
            limit_mb = MAX_APK_BYTES // (1024 * 1024)
            self._reject(413, f"APK 过大，最大支持 {limit_mb} MB")
            return

        try:
            devices = list_devices()
        except Exception as exc:  # noqa: BLE001
            self._reject(500, f"读取设备列表失败：{exc}")
            return
        if not any(d["serial"] == serial and d["state"] == "device" for d in devices):
            self._reject(409, "设备不在线或未授权，请刷新设备列表后重试")
            return

        if not begin_install(serial):
            self._reject(409, "该设备正在安装，请等待完成")
            return

        options = install_options_from_query(query)
        fd = None
        tmp_path = None
        timeout_set = False
        prev_timeout = None
        lock_held = True
        try:
            # 流式写入临时文件，避免把大 APK 整体读进内存；临时文件名不取自上传文件名
            fd, tmp_path = tempfile.mkstemp(prefix="adb_remote_", suffix=".apk")
            prev_timeout = self.connection.gettimeout()
            self.connection.settimeout(UPLOAD_TIMEOUT)
            timeout_set = True
            with os.fdopen(fd, "wb") as fp:
                fd = None
                remaining = length
                while remaining > 0:
                    chunk = self.rfile.read(min(1024 * 1024, remaining))
                    if not chunk:
                        raise ConnectionError("上传中断")
                    fp.write(chunk)
                    remaining -= len(chunk)
            if not is_valid_apk(tmp_path):
                self._json({"ok": False, "error": "文件不是有效的 APK（缺少 AndroidManifest.xml）"}, 400)
                return
            try:
                result = install_apk(serial, tmp_path, options)
            except Exception as exc:  # noqa: BLE001
                result = {"ok": False, "ms": 0, "code": "", "message": str(exc), "detail": ""}
            # 返回响应前先删临时文件并释放设备锁，客户端拿到结果时资源已清理完毕
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            else:
                tmp_path = None
            end_install(serial)
            lock_held = False
            result.update({"serial": serial, "filename": name, "size": length})
            self._json(result)
        except (TimeoutError, socket.timeout):
            self.close_connection = True
            self._json({"ok": False, "error": "上传超时"}, 400)
        except ConnectionError as exc:
            self.close_connection = True
            self._json({"ok": False, "error": str(exc) or "上传中断"}, 400)
        except OSError as exc:
            self.close_connection = True
            self._json({"ok": False, "error": "保存上传文件失败：" + str(exc)}, 500)
        finally:
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass
            if tmp_path:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass
            if timeout_set:
                try:
                    self.connection.settimeout(prev_timeout)
                except OSError:
                    pass
            if lock_held:
                end_install(serial)

    def do_POST(self):
        if not self._origin_allowed():
            self._reject(403, "forbidden")
            return
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if path == "/api/install":
            self._handle_install(parsed, ctype)
            return
        # 其余接口只接受 JSON 请求体：跨站页面用 text/plain 也能发简单请求，必须挡掉
        if ctype != "application/json":
            self._reject(415, "Content-Type 需为 application/json")
            return
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8") or "{}")
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._json({"ok": False, "error": "bad json"}, 400)
            return
        if not isinstance(payload, dict):
            self._json({"ok": False, "error": "bad json"}, 400)
            return

        if path == "/api/connect":
            addr = normalize_connect_addr(payload.get("addr"))
            if not addr:
                self._json({"ok": False, "error": "地址格式需为 IP:端口，例如 192.168.1.20:5555"}, 400)
                return
            try:
                result = connect_device(addr)
            except Exception as exc:  # noqa: BLE001
                result = {"ok": False, "addr": addr, "message": str(exc)}
            self._json(result)
            return

        if path == "/api/disconnect":
            target = payload.get("serial")
            if not is_network_serial(target):
                self._json({"ok": False, "error": "只能断开网络调试设备"}, 400)
                return
            try:
                result = disconnect_device(target)
            except Exception as exc:  # noqa: BLE001
                result = {"ok": False, "serial": target, "message": str(exc)}
            self._json(result)
            return

        serial = payload.get("serial") or self._auto_serial()

        if path == "/api/key":
            if not serial:
                self._json({"ok": False, "error": "无可用设备"})
                return
            code = self._parse_keycode(payload)
            if code is None:
                return
            count = payload.get("count", 1)
            try:
                result = send_keys(serial, code, count)
            except Exception as exc:  # noqa: BLE001
                result = {"ok": False, "ms": 0, "message": str(exc)}
            self._json(result)
            return

        if path == "/api/hold/start":
            if not serial:
                self._json({"ok": False, "error": "无可用设备"})
                return
            code = self._parse_keycode(payload)
            if code is None:
                return
            try:
                interval = int(payload.get("interval", 140))
            except (TypeError, ValueError):
                interval = 140
            state = HOLDER.start(serial, code, interval)
            self._json({"ok": True, **state})
            return

        if path == "/api/hold/stop":
            HOLDER.stop()
            self._json({"ok": True})
            return

        self._json({"ok": False, "error": "not found"}, 404)

    @staticmethod
    def _auto_serial():
        try:
            devices = list_devices()
        except Exception:  # noqa: BLE001
            return ""
        for d in devices:
            if d["state"] == "device":
                return d["serial"]
        return ""


class TVHTTPServer(ThreadingHTTPServer):
    # Windows 上 SO_REUSEADDR 允许强行绑定到已被监听的端口，会导致两个实例抢同一端口；
    # POSIX 上保留默认值，避免重启时 TIME_WAIT 导致端口漂移
    allow_reuse_address = os.name != "nt"


def pick_port(preferred, host="127.0.0.1"):
    """探测可用端口。这里不能设 SO_REUSEADDR，否则会把已占用的端口误判为空闲。"""
    for port in range(preferred, preferred + 40):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind((host, port))
                return port
            except OSError:
                continue
    raise RuntimeError("找不到可用端口")


def main():
    global ADB

    parser = argparse.ArgumentParser(description="安卓 ADB 电视遥控器")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--adb", default=None, help="adb 可执行文件的完整路径")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址，手机同网段访问可设 0.0.0.0")
    args = parser.parse_args()

    ADB = find_adb(args.adb)
    if not ADB:
        print("[x] 没找到 adb。请安装 Android SDK platform-tools，或用 --adb 指定路径。")
        print("    下载地址: https://developer.android.com/tools/releases/platform-tools")
        input("按回车退出...")
        return 2

    port = pick_port(args.port, args.host)
    url = f"http://127.0.0.1:{port}/"

    try:
        devices = list_devices()
    except Exception as exc:  # noqa: BLE001
        devices = []
        print(f"[!] 读取设备列表失败: {exc}")

    print("=" * 58)
    print("  安卓 ADB 电视遥控器")
    print("=" * 58)
    print(f"  adb     : {ADB}")
    print(f"  地址    : {url}")
    if devices:
        for d in devices:
            mark = "*" if d["state"] == "device" else "-"
            print(f"  {mark} 设备  : {d['serial']}  {d['model']}  [{d['state']}]")
    else:
        print("  [!] 当前没有设备连接，插上 USB 并开启 USB 调试后刷新页面即可")
    print("-" * 58)
    print("  Ctrl+C 停止服务")
    print("=" * 58)

    httpd = TVHTTPServer((args.host, port), Handler)
    httpd.daemon_threads = True

    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
    finally:
        HOLDER.stop()
        httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())