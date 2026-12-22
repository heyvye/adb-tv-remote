#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""不依赖真实 adb 的本地自测：python -m unittest discover -s tests -v"""

import http.client
import json
import threading
import time
import unittest
from unittest import mock

import tv_remote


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
