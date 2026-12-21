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
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
NO_WINDOW = 0x08000000 if os.name == "nt" else 0

ADB = None
APP_VERSION = "1.0.0"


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


def device_link(serial, fields):
    """只有 IP:端口 / TLS 序列号才算网络调试；Windows adb 通常不输出 usb: 字段，其余默认 USB。"""
    if IP_SERIAL.match(serial) or "adb-tls-connect" in serial:
        return "wifi"
    return "usb"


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
                self._json({"ok": True, "devices": list_devices()})
            except Exception as exc:  # noqa: BLE001
                self._json({"ok": False, "error": str(exc), "devices": []})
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

    def do_POST(self):
        if not self._origin_allowed():
            self._reject(403, "forbidden")
            return
        # 只接受 JSON 请求体：跨站页面用 text/plain 也能发简单请求，必须挡掉
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":
            self._reject(415, "Content-Type 需为 application/json")
            return
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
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