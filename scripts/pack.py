# -*- coding: utf-8 -*-
"""把 app.html + proto_data.js 打包成单文件 求职助手.html"""
import os, io, re

base = os.path.join(os.path.dirname(__file__), "..", "prototype")
app = open(os.path.join(base, "app.html"), encoding="utf-8").read()
data = open(os.path.join(base, "proto_data.js"), encoding="utf-8").read()

tag = '<script src="proto_data.js"></script>'
assert tag in app, "找不到数据脚本标签"
out = app.replace(tag, "<script>" + data + "</script>")
dst = os.path.join(base, "求职助手.html")
open(dst, "w", encoding="utf-8").write(out)
print("ok", round(os.path.getsize(dst) / 1024), "KB")

# 语法校验用
blocks = re.findall(r"<script>(.*?)</script>", out, re.S)
open(os.path.join(base, "_check.js"), "w", encoding="utf-8").write(blocks[-1])
