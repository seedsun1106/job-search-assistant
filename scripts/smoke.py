# -*- coding: utf-8 -*-
"""投递流水线原型 · 一条命令跑冒烟回归。

用法：
    python scripts/smoke.py            # 测 prototype/app.html
    python scripts/smoke.py --packed   # 测打包产物 求职助手.html

做的事：把 prototype/_smoke.js 注入页面副本 → 起本地静态服务 → Chrome headless
跑一遍 → 取回 <pre id="smoke"> 的结果 → 打印。退出码非 0 表示有 FAIL。

为什么不看截图：截图只能看「像不像」，量不出「置顶是否真排第一」「草稿是否真存进去」。
"""
import os, re, sys, time, socket, subprocess, tempfile, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.join(HERE, "..", "prototype")
SMOKE = os.path.join(BASE, "_smoke.js")

CHROME_CANDIDATES = [
    r"C:/Program Files/Google/Chrome/Application/chrome.exe",
    r"C:/Program Files (x86)/Google/Chrome/Application/chrome.exe",
    r"C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
]


def find_browser():
    for p in CHROME_CANDIDATES:
        if os.path.exists(p):
            return p
    raise SystemExit("找不到 Chrome/Edge，无法跑冒烟。请改 CHROME_CANDIDATES。")


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def build_page(packed):
    src = os.path.join(BASE, "求职助手.html" if packed else "app.html")
    if not os.path.exists(src):
        raise SystemExit("找不到页面：" + src)
    html = open(src, encoding="utf-8").read()
    js = open(SMOKE, encoding="utf-8").read()
    # 打包产物已内联数据，app.html 仍引用 proto_data.js，两者都能被本地服务提供
    marker = "</body>"
    i = html.rfind(marker)
    if i < 0:
        raise SystemExit("页面里找不到 </body>")
    out_name = "_smoke_run.html"
    dst = os.path.join(BASE, out_name)
    open(dst, "w", encoding="utf-8").write(html[:i] + "<script>\n" + js + "\n</script>\n" + html[i:])
    return dst, out_name


def main():
    packed = "--packed" in sys.argv
    dst, out_name = build_page(packed)
    port = free_port()
    srv = subprocess.Popen(
        [sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
        cwd=BASE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    profile = tempfile.mkdtemp(prefix="smoke_")
    try:
        # 等服务器起来
        for _ in range(40):
            try:
                socket.create_connection(("127.0.0.1", port), 0.2).close()
                break
            except OSError:
                time.sleep(0.1)

        url = "http://127.0.0.1:%d/%s" % (port, out_name)
        browser = find_browser()
        cmd = [
            browser, "--headless=new", "--disable-gpu", "--no-first-run",
            "--user-data-dir=" + profile,
            "--virtual-time-budget=12000",
            "--window-size=1440,900",
            "--dump-dom", url,
        ]
        r = subprocess.run(cmd, capture_output=True, timeout=90)
        dom = r.stdout.decode("utf-8", "replace")

        m = re.search(r'<pre id="smoke"[^>]*>(.*?)</pre>', dom, re.S)
        if not m:
            title = re.search(r"<title>([^<]*)</title>", dom)
            print("没拿到结果。title=%s  dom 长度=%d" % (title.group(1) if title else "?", len(dom)))
            print("常见原因：页面脚本报错导致冒烟脚本没跑完；先 node --check 一下内联脚本。")
            return 2

        text = re.sub(r"<[^>]*>", "", m.group(1))
        text = text.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")
        print(text)
        fails = [ln for ln in text.split("\n") if ln.startswith("FAIL")]
        print("=" * 60)
        print("目标：%s" % ("求职助手.html（打包版）" if packed else "app.html（源文件）"))
        print("结果：%s" % ("全部通过" if not fails else "%d 项失败" % len(fails)))
        return 0 if not fails else 1
    finally:
        srv.terminate()
        try:
            srv.wait(timeout=5)
        except Exception:
            srv.kill()
        shutil.rmtree(profile, ignore_errors=True)
        if os.path.exists(dst):
            os.remove(dst)


if __name__ == "__main__":
    sys.exit(main())
