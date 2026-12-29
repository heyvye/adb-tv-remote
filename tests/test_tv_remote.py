#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""不依赖真实 adb 的本地自测：python -m unittest discover -s tests -v"""

import http.client
import io
import json
import os
import tempfile
import threading
import time
import unittest
import urllib.parse
import zipfile
from unittest import mock

import tv_remote


def make_apk_bytes():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("AndroidManifest.xml", b"<manifest/>")
    return buf.getvalue()


class ParseDeviceInfoTest(unittest.TestCase):
    def test_parse_normal(self):
        text = (
            "__MODEL__\nPixel_8\n"
            "__ANDROID__\n14\n"
            "__SDK__\n34\n"
            "__FOCUS__\n"
            "  mCurrentFocus=Window{abc u0 com.foo/com.foo.MainActivity}\n"
        )
        info = tv_remote.parse_device_info(text)
        self.assertEqual(info["model"], "Pixel_8")
        self.assertEqual(info["android"], "14")
        self.assertEqual(info["sdk"], "34")
        self.assertEqual(info["activity"], "com.foo/com.foo.MainActivity")
        self.assertTrue(info["ok"])

    def test_parse_empty_model_does_not_shift_fields(self):
        text = (
            "__MODEL__\n\n"
            "__ANDROID__\n14\n"
            "__SDK__\n34\n"
            "__FOCUS__\n"
        )
        info = tv_remote.parse_device_info(text, ok=False)
        self.assertEqual(info["model"], "")
        self.assertEqual(info["android"], "14")
        self.assertEqual(info["sdk"], "34")
        self.assertEqual(info["activity"], "")
        self.assertFalse(info["ok"])


class DeviceLinkTest(unittest.TestCase):
    def test_usb_without_usb_field(self):
        fields = ["product:PD2547M", "model:V2547DA", "device:PD2547", "transport_id:1"]
        self.assertEqual(tv_remote.device_link("10AG3K0184001YM", fields), "usb")

    def test_wifi_ip_port(self):
        self.assertEqual(tv_remote.device_link("192.168.3.20:5555", []), "wifi")
        self.assertEqual(tv_remote.device_link("[fe80::1]:5555", []), "wifi")

    def test_wifi_tls_serial(self):
        self.assertEqual(
            tv_remote.device_link("adb-R58M-abc._adb-tls-connect._tcp", []),
            "wifi",
        )

    def test_emulator_is_usb(self):
        self.assertEqual(tv_remote.device_link("emulator-5554", []), "usb")


class DiscoveryTest(unittest.TestCase):
    MDNS_OUTPUT = (
        "List of discovered mdns services\n"
        "adb-613C6BE805B80800A08D _adb._tcp 192.168.3.20:5555\n"
        "adb-R58M-abc _adb-tls-connect._tcp 192.168.3.21:37000\n"
        "adb-R58M-abc _adb-tls-connect._tcp 192.168.3.21:37000\n"
        "adb-pair _adb-tls-pairing._tcp 192.168.3.22:37001\n"
    )

    def test_normalize_connect_addr(self):
        cases = {
            "192.168.3.20:5555": "192.168.3.20:5555",
            " 192.168.3.20:5555 ": "192.168.3.20:5555",
            "[fe80::1]:5555": "[fe80::1]:5555",
            "fe80::1:5555": "[fe80::1]:5555",
            "tv.local:5555": "tv.local:5555",
            "": "",
            "192.168.3.20": "",
            "bad host:5555": "",
            "-x:5555": "",
            "192.168.3.20:0": "",
            "192.168.3.20:70000": "",
            "192.168.3.20:abc": "",
            "1.2.3.4:5555; rm -rf /": "",
        }
        for raw, expected in cases.items():
            self.assertEqual(tv_remote.normalize_connect_addr(raw), expected, raw)

    def test_parse_mdns_services_filters_types_and_duplicates(self):
        items = tv_remote.parse_mdns_services(self.MDNS_OUTPUT)
        self.assertEqual(
            [(i["addr"], i["type"]) for i in items],
            [
                ("192.168.3.20:5555", "_adb._tcp"),
                ("192.168.3.21:37000", "_adb-tls-connect._tcp"),
            ],
        )

    def test_discover_excludes_connected(self):
        with mock.patch.object(tv_remote, "run_adb",
                               return_value=(0, self.MDNS_OUTPUT.encode(), b"")):
            items = tv_remote.discover_devices(["192.168.3.20:5555"])
        self.assertEqual([i["addr"] for i in items], ["192.168.3.21:37000"])

        with mock.patch.object(tv_remote, "run_adb",
                               return_value=(0, self.MDNS_OUTPUT.encode(), b"")):
            items = tv_remote.discover_devices(
                ["adb-R58M-abc._adb-tls-connect._tcp"])
        self.assertEqual([i["addr"] for i in items], ["192.168.3.20:5555"])

    def test_connect_device_success_and_failure(self):
        with mock.patch.object(tv_remote, "run_adb",
                               return_value=(0, b"connected to 192.168.3.20:5555\n", b"")):
            result = tv_remote.connect_device("192.168.3.20:5555")
        self.assertTrue(result["ok"])
        self.assertIn("connected to", result["message"])

        with mock.patch.object(tv_remote, "run_adb",
                               return_value=(0, b"failed to connect to '192.168.3.20:5555': Connection refused\n", b"")):
            result = tv_remote.connect_device("192.168.3.20:5555")
        self.assertFalse(result["ok"])

    def test_network_serial_validation(self):
        self.assertTrue(tv_remote.is_network_serial("192.168.3.20:5555"))
        self.assertTrue(tv_remote.is_network_serial("[fe80::1]:5555"))
        self.assertTrue(tv_remote.is_network_serial("adb-R58M-abc._adb-tls-connect._tcp"))
        for value in ("", "10AG3K0184001YM", "-x", "192.168.3.20:5555; rm", None):
            self.assertFalse(tv_remote.is_network_serial(value), value)

    def test_disconnect_device_success_and_failure(self):
        with mock.patch.object(tv_remote, "run_adb",
                               return_value=(0, b"disconnected 192.168.3.20:5555\n", b"")):
            result = tv_remote.disconnect_device("192.168.3.20:5555")
        self.assertTrue(result["ok"])
        self.assertIn("disconnected", result["message"])

        with mock.patch.object(tv_remote, "run_adb",
                               return_value=(1, b"error: no such device '192.168.3.20:5555'\n", b"")):
            result = tv_remote.disconnect_device("192.168.3.20:5555")
        self.assertFalse(result["ok"])

        result = tv_remote.disconnect_device("10AG3K0184001YM")
        self.assertFalse(result["ok"])


class ApkValidationTest(unittest.TestCase):
    def test_sanitize_name(self):
        self.assertEqual(tv_remote.sanitize_apk_name("我的应用.apk"), "我的应用.apk")
        self.assertEqual(tv_remote.sanitize_apk_name("C:\\tmp\\demo.APK"), "demo.APK")
        self.assertEqual(tv_remote.sanitize_apk_name("../../evil.apk"), "evil.apk")
        self.assertEqual(tv_remote.sanitize_apk_name("a\x00b\n.apk"), "ab.apk")
        for bad in ("", "app.zip", "app.exe", "../", None):
            self.assertEqual(tv_remote.sanitize_apk_name(bad), "", repr(bad))

    def test_valid_apk_requires_manifest(self):
        with tempfile.TemporaryDirectory() as td:
            good = os.path.join(td, "good.apk")
            with zipfile.ZipFile(good, "w") as zf:
                zf.writestr("AndroidManifest.xml", b"<manifest/>")
            self.assertTrue(tv_remote.is_valid_apk(good))

            no_manifest = os.path.join(td, "no_manifest.apk")
            with zipfile.ZipFile(no_manifest, "w") as zf:
                zf.writestr("classes.dex", b"x")
            self.assertFalse(tv_remote.is_valid_apk(no_manifest))

            empty_manifest = os.path.join(td, "empty_manifest.apk")
            with zipfile.ZipFile(empty_manifest, "w") as zf:
                zf.writestr("AndroidManifest.xml", b"")
            self.assertFalse(tv_remote.is_valid_apk(empty_manifest))

            not_zip = os.path.join(td, "not.apk")
            with open(not_zip, "wb") as f:
                f.write(b"hello")
            self.assertFalse(tv_remote.is_valid_apk(not_zip))
            self.assertFalse(tv_remote.is_valid_apk(os.path.join(td, "missing.apk")))


class InstallOptionsTest(unittest.TestCase):
    def test_query_defaults_and_values(self):
        query = urllib.parse.parse_qs("downgrade=1&grant=true&test=0")
        opts = tv_remote.install_options_from_query(query)
        self.assertEqual(
            opts, {"replace": True, "downgrade": True, "grant": True, "test": False})
        query = urllib.parse.parse_qs("replace=0")
        opts = tv_remote.install_options_from_query(query)
        self.assertEqual(
            opts, {"replace": False, "downgrade": False, "grant": False, "test": False})

    def test_unknown_and_invalid_options_ignored(self):
        opts = tv_remote.normalize_install_options(
            {"grant": True, "replace": "no", "evil": True, "-x": 1})
        self.assertEqual(
            opts, {"replace": True, "downgrade": False, "grant": True, "test": False})
        self.assertEqual(
            tv_remote.normalize_install_options(None),
            {"replace": True, "downgrade": False, "grant": False, "test": False})


class InstallResultTest(unittest.TestCase):
    def test_success(self):
        r = tv_remote.parse_install_result(
            0, b"Performing Streamed Install\nSuccess\n", b"")
        self.assertTrue(r["ok"])
        self.assertEqual(r["code"], "")
        self.assertEqual(r["message"], "安装成功")

    def test_failure_known_code(self):
        raw = (
            b"Performing Streamed Install\nadb: failed to install app.apk: "
            b"Failure [INSTALL_FAILED_VERSION_DOWNGRADE: Update version code 1 is lower]\n"
        )
        r = tv_remote.parse_install_result(1, raw, b"")
        self.assertFalse(r["ok"])
        self.assertEqual(r["code"], "INSTALL_FAILED_VERSION_DOWNGRADE")
        self.assertIn("允许降级", r["message"])
        self.assertIn("Failure", r["detail"])

    def test_failure_unknown_code_keeps_reason(self):
        r = tv_remote.parse_install_result(
            1, b"Failure [INSTALL_FAILED_SOMETHING: some reason]", b"")
        self.assertFalse(r["ok"])
        self.assertEqual(r["code"], "INSTALL_FAILED_SOMETHING")
        self.assertIn("some reason", r["message"])

    def test_failure_without_code_uses_raw(self):
        r = tv_remote.parse_install_result(1, b"", b"adb: device 'S1' not found")
        self.assertFalse(r["ok"])
        self.assertEqual(r["code"], "")
        self.assertIn("not found", r["message"])
        self.assertIn("not found", r["detail"])

    def test_nonzero_exit_is_failure_even_with_success_word(self):
        r = tv_remote.parse_install_result(1, b"Success\nweird", b"")
        self.assertFalse(r["ok"])

    def test_timeout(self):
        r = tv_remote.parse_install_result(1, b"", b"adb timeout")
        self.assertFalse(r["ok"])
        self.assertEqual(r["code"], "TIMEOUT")
        self.assertIn("超时", r["message"])

    def test_zero_exit_without_success_word(self):
        r = tv_remote.parse_install_result(0, b"", b"")
        self.assertFalse(r["ok"])
        self.assertIn("未返回", r["message"])


class InstallApkTest(unittest.TestCase):
    def test_flags_and_timeout(self):
        with mock.patch.object(tv_remote, "run_adb",
                               return_value=(0, b"Success\n", b"")) as run:
            r = tv_remote.install_apk(
                "S1", "C:/tmp/a b.apk",
                {"replace": True, "downgrade": False, "grant": True, "test": True})
        args, kwargs = run.call_args
        self.assertEqual(args[0], ["install", "-r", "-g", "-t", "C:/tmp/a b.apk"])
        self.assertEqual(kwargs, {"serial": "S1", "timeout": tv_remote.INSTALL_TIMEOUT})
        self.assertTrue(r["ok"])
        self.assertGreaterEqual(r["ms"], 0)

    def test_defaults_to_replace_only(self):
        with mock.patch.object(tv_remote, "run_adb",
                               return_value=(0, b"Success\n", b"")) as run:
            tv_remote.install_apk("S1", "/tmp/a.apk")
        self.assertEqual(run.call_args[0][0], ["install", "-r", "/tmp/a.apk"])

    def test_replace_can_be_disabled(self):
        with mock.patch.object(tv_remote, "run_adb",
                               return_value=(0, b"Success\n", b"")) as run:
            tv_remote.install_apk("S1", "/tmp/a.apk", {"replace": False})
        self.assertEqual(run.call_args[0][0], ["install", "/tmp/a.apk"])

    def test_failure_result(self):
        with mock.patch.object(
                tv_remote, "run_adb",
                return_value=(1, b"Failure [INSTALL_FAILED_INSUFFICIENT_STORAGE]\n", b"")):
            r = tv_remote.install_apk("S1", "/tmp/a.apk")
        self.assertFalse(r["ok"])
        self.assertEqual(r["code"], "INSTALL_FAILED_INSUFFICIENT_STORAGE")
        self.assertIn("存储", r["message"])


class InstallLockTest(unittest.TestCase):
    def test_single_device_lock(self):
        serial = "TEST-LOCK-DEVICE"
        tv_remote.end_install(serial)
        self.assertTrue(tv_remote.begin_install(serial))
        self.assertFalse(tv_remote.begin_install(serial))
        self.assertTrue(tv_remote.begin_install(serial + "-2"))
        tv_remote.end_install(serial)
        tv_remote.end_install(serial + "-2")
        self.assertTrue(tv_remote.begin_install(serial))
        tv_remote.end_install(serial)


class HostHeaderTest(unittest.TestCase):
    def test_allowed(self):
        for value in ("localhost", "localhost:8765", "127.0.0.1:8765",
                      "[::1]:8765", "192.168.1.5:8765"):
            self.assertTrue(tv_remote.host_header_allowed(value), value)

    def test_rejected(self):
        for value in ("", "evil.com", "evil.com:8765", "localhost:abc",
                      "127.0.0.1:8765/", "[::1"):
            self.assertFalse(tv_remote.host_header_allowed(value), value)


class FakeHandlerTest(unittest.TestCase):
    def setUp(self):
        tv_remote.ADB = "adb"
        self.httpd = tv_remote.TVHTTPServer(("127.0.0.1", 0), tv_remote.Handler)
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        tv_remote.HOLDER.stop()
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=2)

    def request(self, method, path, body=None, headers=None, raw_body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        h = {"Host": "127.0.0.1:%d" % self.port}
        data = None
        if raw_body is not None:
            data = raw_body
        elif body is not None:
            data = json.dumps(body).encode("utf-8")
            h["Content-Type"] = "application/json"
        if headers:
            h.update(headers)
        conn.request(method, path, body=data, headers=h)
        res = conn.getresponse()
        payload = res.read()
        conn.close()
        return res.status, payload

    def upload_request(self, serial="S1", name="demo.apk", data=None,
                       ctype="application/vnd.android.package-archive",
                       extra_headers=None, query=""):
        if data is None:
            data = make_apk_bytes()
        headers = {"Content-Type": ctype}
        if name is not None:
            headers["X-File-Name"] = urllib.parse.quote(name, safe="")
        if extra_headers:
            headers.update(extra_headers)
        path = "/api/install?serial=" + urllib.parse.quote(serial, safe="") + query
        return self.request("POST", path, raw_body=data, headers=headers)

    def test_get_ping_ok(self):
        status, body = self.request("GET", "/api/ping")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertTrue(data["ok"])
        self.assertEqual(data["version"], tv_remote.APP_VERSION)

    def test_get_devices_includes_discovered(self):
        fake_devices = [{"serial": "S1", "state": "device", "model": "Phone", "link": "usb"}]
        fake_discovered = [{"addr": "192.168.3.20:5555", "name": "adb-tv", "type": "_adb._tcp"}]
        with mock.patch.object(tv_remote, "list_devices", return_value=fake_devices), \
             mock.patch.object(tv_remote, "discover_devices", return_value=fake_discovered):
            status, body = self.request("GET", "/api/devices")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual(data["devices"], fake_devices)
        self.assertEqual(data["discovered"], fake_discovered)

    def test_connect_validates_addr(self):
        for addr in ("", "192.168.3.20", "bad host:5555", "-x:5555", "1.2.3.4:70000"):
            status, _ = self.request("POST", "/api/connect", body={"addr": addr})
            self.assertEqual(status, 400, addr)

    def test_connect_calls_adb(self):
        result = {"ok": True, "addr": "192.168.3.20:5555", "message": "connected to 192.168.3.20:5555"}
        with mock.patch.object(tv_remote, "connect_device", return_value=result) as connect:
            status, body = self.request(
                "POST", "/api/connect", body={"addr": "192.168.3.20:5555"})
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(body)["ok"])
        connect.assert_called_once_with("192.168.3.20:5555")

    def test_disconnect_validates_serial(self):
        for serial in ("", "10AG3K0184001YM", "-x", "192.168.3.20:5555; rm"):
            status, _ = self.request("POST", "/api/disconnect", body={"serial": serial})
            self.assertEqual(status, 400, serial)

    def test_disconnect_calls_adb(self):
        result = {"ok": True, "serial": "192.168.3.20:5555",
                  "message": "disconnected 192.168.3.20:5555"}
        with mock.patch.object(tv_remote, "disconnect_device", return_value=result) as disconnect:
            status, body = self.request(
                "POST", "/api/disconnect", body={"serial": "192.168.3.20:5555"})
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(body)["ok"])
        disconnect.assert_called_once_with("192.168.3.20:5555")

    def test_get_rejects_foreign_host(self):
        status, _ = self.request("GET", "/api/ping", headers={"Host": "evil.example"})
        self.assertEqual(status, 403)

    def test_post_rejects_foreign_origin(self):
        status, _ = self.request(
            "POST", "/api/key", body={"serial": "S1", "code": 23},
            headers={"Origin": "http://evil.example"},
        )
        self.assertEqual(status, 403)

    def test_post_accepts_same_origin(self):
        with mock.patch.object(tv_remote, "send_keys",
                               return_value={"ok": True, "ms": 3, "message": ""}):
            status, body = self.request(
                "POST", "/api/key", body={"serial": "S1", "code": 23},
                headers={"Origin": "http://127.0.0.1:%d" % self.port},
            )
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(body)["ok"])

    def test_post_requires_json_content_type(self):
        payload = json.dumps({"serial": "S1", "code": 23}).encode("utf-8")
        status, _ = self.request(
            "POST", "/api/key", raw_body=payload,
            headers={"Content-Type": "text/plain"},
        )
        self.assertEqual(status, 415)

    def test_install_success_streams_apk_and_cleans_temp(self):
        apk = make_apk_bytes()
        seen = {}

        def fake_install(serial, path, options):
            seen.update(serial=serial, path=path, options=options,
                        exists=os.path.exists(path))
            with open(path, "rb") as f:
                seen["data"] = f.read()
            return {"ok": True, "ms": 12, "code": "", "message": "安装成功",
                    "detail": "Success"}

        devices = [{"serial": "S1", "state": "device", "model": "Phone", "link": "usb"}]
        with mock.patch.object(tv_remote, "list_devices", return_value=devices), \
             mock.patch.object(tv_remote, "install_apk", side_effect=fake_install) as install:
            status, body = self.upload_request(
                "S1", "测试 应用.apk", apk, query="&replace=0&grant=1&test=1")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertTrue(data["ok"])
        self.assertEqual(data["serial"], "S1")
        self.assertEqual(data["filename"], "测试 应用.apk")
        self.assertEqual(data["size"], len(apk))
        self.assertEqual(seen["serial"], "S1")
        self.assertTrue(seen["exists"])
        self.assertEqual(seen["data"], apk)
        self.assertEqual(
            seen["options"],
            {"replace": False, "downgrade": False, "grant": True, "test": True})
        install.assert_called_once()
        self.assertFalse(os.path.exists(seen["path"]))
        self.assertTrue(tv_remote.begin_install("S1"))
        tv_remote.end_install("S1")

    def test_install_defaults_name_and_options(self):
        devices = [{"serial": "S1", "state": "device", "model": "Phone", "link": "usb"}]
        result = {"ok": True, "ms": 1, "code": "", "message": "安装成功", "detail": "Success"}
        with mock.patch.object(tv_remote, "list_devices", return_value=devices), \
             mock.patch.object(tv_remote, "install_apk", return_value=result) as install:
            status, body = self.upload_request("S1", name=None)
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual(data["filename"], "app.apk")
        self.assertEqual(install.call_args[0][2],
                         {"replace": True, "downgrade": False, "grant": False, "test": False})

    def test_install_failure_is_json(self):
        devices = [{"serial": "S1", "state": "device", "model": "Phone", "link": "usb"}]
        result = {"ok": False, "ms": 8, "code": "INSTALL_FAILED_VERSION_DOWNGRADE",
                  "message": "版本号低于设备上已安装的版本，可勾选「允许降级」后重试",
                  "detail": "Failure [INSTALL_FAILED_VERSION_DOWNGRADE]"}
        with mock.patch.object(tv_remote, "list_devices", return_value=devices), \
             mock.patch.object(tv_remote, "install_apk", return_value=result):
            status, body = self.upload_request("S1")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertFalse(data["ok"])
        self.assertEqual(data["code"], "INSTALL_FAILED_VERSION_DOWNGRADE")
        self.assertIn("允许降级", data["message"])

    def test_install_requires_apk_content_type(self):
        with mock.patch.object(tv_remote, "install_apk") as install:
            status, _ = self.upload_request("S1", ctype="application/json")
        self.assertEqual(status, 415)
        install.assert_not_called()

    def test_install_rejects_foreign_origin(self):
        with mock.patch.object(tv_remote, "install_apk") as install:
            status, _ = self.upload_request(
                "S1", extra_headers={"Origin": "http://evil.example"})
        self.assertEqual(status, 403)
        install.assert_not_called()

    def test_install_validates_serial_and_name(self):
        devices = [{"serial": "S1", "state": "device", "model": "Phone", "link": "usb"}]
        with mock.patch.object(tv_remote, "list_devices", return_value=devices), \
             mock.patch.object(tv_remote, "install_apk") as install:
            status, _ = self.request(
                "POST", "/api/install", raw_body=make_apk_bytes(),
                headers={"Content-Type": "application/vnd.android.package-archive"})
            self.assertEqual(status, 400)
            status, _ = self.upload_request("S1", "evil.exe")
            self.assertEqual(status, 400)
        install.assert_not_called()

    def test_install_rejects_offline_device(self):
        devices = [{"serial": "S1", "state": "unauthorized", "model": "Phone",
                    "link": "usb"}]
        with mock.patch.object(tv_remote, "list_devices", return_value=devices), \
             mock.patch.object(tv_remote, "install_apk") as install:
            status, _ = self.upload_request("S1")
        self.assertEqual(status, 409)
        install.assert_not_called()

    def test_install_rejects_invalid_apk(self):
        devices = [{"serial": "S1", "state": "device", "model": "Phone", "link": "usb"}]
        with mock.patch.object(tv_remote, "list_devices", return_value=devices), \
             mock.patch.object(tv_remote, "install_apk") as install:
            status, body = self.upload_request("S1", "fake.apk", b"not an apk")
        self.assertEqual(status, 400)
        self.assertIn("APK", json.loads(body)["error"])
        install.assert_not_called()

    def test_install_rejects_too_large(self):
        with mock.patch.object(tv_remote, "MAX_APK_BYTES", 8), \
             mock.patch.object(tv_remote, "install_apk") as install:
            status, _ = self.upload_request("S1", data=b"x" * 16)
        self.assertEqual(status, 413)
        install.assert_not_called()

    def test_install_rejects_busy_device(self):
        devices = [{"serial": "S1", "state": "device", "model": "Phone", "link": "usb"}]
        with mock.patch.object(tv_remote, "list_devices", return_value=devices), \
             mock.patch.object(tv_remote, "begin_install", return_value=False), \
             mock.patch.object(tv_remote, "end_install") as end, \
             mock.patch.object(tv_remote, "install_apk") as install:
            status, _ = self.upload_request("S1")
        self.assertEqual(status, 409)
        install.assert_not_called()
        end.assert_not_called()

    def test_key_range_checked(self):
        for code in (-1, 338, "abc", None):
            status, _ = self.request("POST", "/api/key", body={"serial": "S1", "code": code})
            self.assertEqual(status, 400, code)

    def test_hold_start_validates_and_defaults_interval(self):
        with mock.patch.object(tv_remote.HOLDER, "start",
                               return_value={"active": True}) as start:
            status, _ = self.request(
                "POST", "/api/hold/start",
                body={"serial": "S1", "code": 338, "interval": 140},
            )
            self.assertEqual(status, 400)
            start.assert_not_called()

            status, _ = self.request(
                "POST", "/api/hold/start",
                body={"serial": "S1", "code": 23, "interval": "abc"},
            )
            self.assertEqual(status, 200)
            start.assert_called_once_with("S1", 23, 140)


class KeyHolderTest(unittest.TestCase):
    def test_clamp_interval_and_stop(self):
        calls = []
        with mock.patch.object(tv_remote, "send_keys",
                               side_effect=lambda serial, code, count=1: calls.append((serial, code, count))):
            state = tv_remote.HOLDER.start("S1", 19, 1)
            self.assertEqual(state["interval_ms"], 45)
            self.assertEqual(state["code"], 19)
            time.sleep(0.1)
            tv_remote.HOLDER.stop()
        self.assertTrue(calls)
        self.assertEqual(calls[0][:2], ("S1", 19))
        self.assertFalse(tv_remote.HOLDER.state["active"])


if __name__ == "__main__":
    unittest.main()
