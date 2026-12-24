#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
zhipu_proxy.py —— 给「求职助手-Demo-接线版.html」用的智谱本地跨域代理（零依赖，只用标准库）

为什么需要它：
  浏览器里 fetch 调 https://open.bigmodel.cn/api/paas/v4/chat/completions 时，
  预检（OPTIONS）响应不带 Access-Control-Allow-Origin，浏览器会直接拦掉（2026-12-22 实测）。
  智谱官方接口本身没问题，只是不给浏览器跨域。

怎么用：
  1) 双击或命令行运行：  python zhipu_proxy.py
  2) HTML 左侧「设置 · AI 连接」：
       - 服务商预设选「智谱 GLM（bigmodel 本地代理）」
       - Base URL 会自动填 http://127.0.0.1:8787/v1
       - 模型名填免费模型：glm-4.7-flash（或 glm-4.5-flash / glm-4-flash-250414，以开放平台为准）
       - API Key 填智谱开放平台的 Key（bigmodel.cn）
  3) 点「测试连接」。

说明：
  - 只监听 127.0.0.1，别人访问不到；只是把请求原样转发给智谱，不存 Key、不落日志。
  - 支持 POST /v1/chat/completions（Demo 只用到这一个），其余路径 404。
  - 端口可用参数改：python zhipu_proxy.py 8787
"""

import json
import sys
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

UPSTREAM = "https://open.bigmodel.cn/api/paas/v4"
HOST, DEFAULT_PORT = "127.0.0.1", 8787
TIMEOUT = 120


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "authorization, content-type")
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.send_header("Access-Control-Max-Age", "600")

    def _json(self, code, body: dict):
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self._cors()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        if self.path.split("?")[0] in ("/", "/health"):
            self._json(200, {"ok": True, "upstream": UPSTREAM})
        else:
            self._json(404, {"error": "not found (proxy only handles POST /v1/chat/completions)"})

    def do_POST(self):
        path = self.path.split("?")[0]
        if path.rstrip("/") != "/v1/chat/completions":
            self._json(404, {"error": "not found (proxy only handles POST /v1/chat/completions)"})
            return

        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        raw = self.rfile.read(length) if length else b""

        auth = self.headers.get("Authorization", "")
        if not auth:
            self._json(400, {"error": "missing Authorization header (fill API Key in Demo settings)"})
            return

        req = urllib.request.Request(
            UPSTREAM + "/chat/completions",
            data=raw,
            method="POST",
            headers={
                "Authorization": auth,
                "Content-Type": self.headers.get("Content-Type", "application/json"),
                "Accept": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                body = r.read()
                self.send_response(r.status)
                self._cors()
                self.send_header("Content-Type", r.headers.get("Content-Type", "application/json"))
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
        except urllib.error.HTTPError as e:
            body = e.read() or b"{}"
            self.send_response(e.code)
            self._cors()
            self.send_header("Content-Type", e.headers.get("Content-Type", "application/json"))
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except Exception as e:  # 网络超时、连接失败等
            self._json(502, {"error": "proxy upstream failed: %s" % e})

    def log_message(self, fmt, *args):
        try:
            sys.stderr.write("[zhipu_proxy] " + (fmt % args) + "\n")
        except Exception:
            pass


def main():
    port = DEFAULT_PORT
    if len(sys.argv) > 1:
        try:
            port = int(sys.argv[1])
        except ValueError:
            sys.exit("端口要是数字，例如：python zhipu_proxy.py 8787")
    srv = ThreadingHTTPServer((HOST, port), Handler)
    print("zhipu_proxy 已启动：http://%s:%d/v1  →  %s" % (HOST, port, UPSTREAM))
    print("在 Demo 设置里选「智谱 GLM（bigmodel 本地代理）」，模型填 glm-4.7-flash，Key 填智谱开放平台的 Key。")
    print("按 Ctrl+C 停止。")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()