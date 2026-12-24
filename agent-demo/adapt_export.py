#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
adapt_export.py —— 把 JD 筛选/话术流水线的产出，转成「求职助手-Demo-接线版.html」能导入的 demo_seed.json

用法（在 Windows 上，项目根目录下）：
  python adapt_export.py ^
    --judged  boss_jd/all_1218_判定.json ^
    --all     boss_jd/all_1218_combined.json boss_jd/all.json ^
    --greetings boss_jd/greet_1208/greetings.json ^
    --claims  boss_jd/sent_claims.jsonl ^
    --apply-log boss_jd/apply_log.jsonl ^
    --out demo_seed.json

字段映射（以 12-18 流程文档写明的字段为准，带别名兜底）：
  判定输出 company/title/url/salary/ratio/learn/decision/hard_ok/hard_hits
  → Demo job 的 company/title/url/salary/ratio/score(ratio*100)/verdict/learn/hardOk/hardHits
  采集 all.json 的 jd_text / 地点
  → Demo job 的 raw / city（按 url join）
  greetings.json 的 text/followup/url/salary/decision
  → Demo job 的 msg.text / msg.followup
  sent_claims.jsonl 的 key = 岗位id|话术哈希
  → Demo job 的 msg.sentAt（只标"已发过"，没有时间就不写）
  apply_log.jsonl
  → Demo job 的 msg.sentAt（best-effort，字段名不固定，认不出就跳过）

Demo 界面里没有、这里也造不出来的 4 个字段：matched / gaps / reason / summary
  —— 判定 json 里有（pipeline.judge 补上后）就原样带过去；没有就留空。
  对应 DSH 指令：见同目录《DSH指令-判定输出补解释字段.md》。
"""

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

# ---------- 通用读取 ----------

LIST_KEYS = ("jobs", "items", "data", "results", "records", "list", "greetings", "all")


def load_json_any(path: Path):
    """读 json，兼容 list / {jobs:[...]} / {url: {...}} 三种形态；返回 list[dict]"""
    with path.open("r", encoding="utf-8") as f:
        obj = json.load(f)
    return normalize_list(obj)


def normalize_list(obj):
    if isinstance(obj, list):
        return [x for x in obj if isinstance(x, dict)]
    if isinstance(obj, dict):
        for k in LIST_KEYS:
            v = obj.get(k)
            if isinstance(v, list):
                return [x for x in v if isinstance(x, dict)]
        # 以 url / id 为 key 的 dict
        vals = [v for v in obj.values() if isinstance(v, dict)]
        if vals and len(vals) == len(obj):
            out = []
            for k, v in obj.items():
                if "url" not in v and str(k).startswith("http"):
                    v = dict(v, url=str(k))
                out.append(v)
            return out
    return []


def load_jsonl(path: Path):
    rows = []
    with path.open("r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                v = json.loads(line)
                if isinstance(v, dict):
                    rows.append(v)
            except Exception:
                pass
    return rows


def pick(d, *keys, default=None):
    """按别名顺序取值（跳过空值）"""
    if not isinstance(d, dict):
        return default
    for k in keys:
        if k in d and d[k] not in (None, ""):
            return d[k]
    return default


def norm_url(u):
    u = str(u or "").strip()
    if not u:
        return ""
    u = u.split("#")[0]
    return u


def extract_job_id(url: str) -> str:
    """从 BOSS url 里抠岗位 id；抠不到返回空串"""
    u = norm_url(url)
    for pat in (r"job_detail/([A-Za-z0-9_\-]+?)\.html", r"[?&]jobId=([A-Za-z0-9_\-]+)", r"/job/([A-Za-z0-9_\-]+)"):
        m = re.search(pat, u)
        if m:
            return m.group(1)
    return ""


def make_id(url: str, company: str, title: str, used: set) -> str:
    jid = extract_job_id(url)
    base = ("j" + jid) if jid else ("j" + hashlib.md5((norm_url(url) or (company + "|" + title)).encode("utf-8")).hexdigest()[:10])
    cand, n = base, 1
    while cand in used:
        n += 1
        cand = base + "-" + str(n)
    used.add(cand)
    return cand


def to_float(x):
    try:
        return float(x)
    except Exception:
        return None


def to_list(x):
    if x is None:
        return []
    if isinstance(x, list):
        return [str(i) for i in x if str(i).strip()]
    s = str(x).strip()
    return [s] if s else []


def parse_ts(x):
    """把各种时间字段尽量转成 'MM-DD HH:MM' 字符串；失败返回 None"""
    if x is None:
        return None
    s = str(x).strip()
    if not s:
        return None
    # 时间戳（秒 / 毫秒）
    if re.fullmatch(r"\d{10}(\.\d+)?", s):
        try:
            return datetime.fromtimestamp(float(s)).strftime("%m-%d %H:%M")
        except Exception:
            return None
    if re.fullmatch(r"\d{13}", s):
        try:
            return datetime.fromtimestamp(float(s) / 1000).strftime("%m-%d %H:%M")
        except Exception:
            return None
    m = re.search(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})[T ]?(\d{1,2})?:?(\d{2})?", s)
    if m:
        y, mo, d, hh, mm = m.groups()
        return "%02d-%02d %s" % (int(mo), int(d), (hh or "00").zfill(2) + ":" + (mm or "00").zfill(2))
    return s[:16]


# ---------- 主要转换 ----------

VERDICT_MAP = {
    "投": "投", "可投": "投", "pass": "投", "yes": "投",
    "待定": "待定", "待确定": "待定", "maybe": "待定", "hold": "待定",
    "不投": "不投", "否决": "不投", "reject": "不投", "no": "不投",
    "无判定": "无判定", "": "无判定",
}


def map_verdict(raw):
    s = str(raw or "").strip()
    if s in VERDICT_MAP:
        return VERDICT_MAP[s]
    low = s.lower()
    if low in VERDICT_MAP:
        return VERDICT_MAP[low]
    # 常见别名
    if "不投" in s or "否决" in s:
        return "不投"
    if "待" in s:
        return "待定"
    if "无判定" in s:
        return "无判定"
    if "投" in s:
        return "投"
    return s or "无判定"


def build_reason(j):
    """judged 里如果有任何像理由的字段就拿来当 reason；没有就空"""
    for k in ("reason", "why", "conclusion", "comment", "explain", "remark", "说明", "结论"):
        v = j.get(k)
        if v:
            return str(v)
    return ""


def norm_matched(x):
    """把判定里的 matched 规整成 Demo 的 [{skill, evidence}]；没有就返回 []"""
    out = []
    if not isinstance(x, list):
        return out
    for it in x[:8]:
        if isinstance(it, dict):
            skill = str(pick(it, "skill", "name", "cap", "能力", default="") or "").strip()
            ev = str(pick(it, "evidence", "reason", "note", "quote", "证据", default="") or "").strip()
            if skill:
                out.append({"skill": skill[:20], "evidence": ev})
        elif isinstance(it, str) and it.strip():
            out.append({"skill": it.strip()[:20], "evidence": ""})
    return out


def norm_gaps(x):
    """把判定里的 gaps 规整成 Demo 的 [{skill, hard, note}]；没有就返回 []"""
    out = []
    if not isinstance(x, list):
        return out
    for it in x[:8]:
        if isinstance(it, dict):
            skill = str(pick(it, "skill", "name", "cap", "能力", default="") or "").strip()
            if not skill:
                continue
            hard = it.get("hard")
            if hard is None:
                hard = it.get("is_hard")
            if isinstance(hard, str):
                hard = hard.strip().lower() in ("1", "true", "yes", "y", "硬", "硬缺")
            note = str(pick(it, "note", "reason", "why", "evidence", "说明", default="") or "").strip()
            out.append({"skill": skill[:20], "hard": bool(hard), "note": note})
        elif isinstance(it, str) and it.strip():
            out.append({"skill": it.strip()[:20], "hard": True, "note": ""})
    return out


def build_index(rows, keys_fn):
    idx = {}
    for r in rows:
        for k in keys_fn(r):
            if k and k not in idx:
                idx[k] = r
    return idx


def main():
    ap = argparse.ArgumentParser(description="JD 流水线产出 → 求职助手 Demo 可导入的 demo_seed.json")
    ap.add_argument("--judged", required=True, help="判定结果 json（如 boss_jd/all_1218_判定.json）")
    ap.add_argument("--all", nargs="*", default=[], help="采集主库 json，可多个（如 all_1218_combined.json all.json）")
    ap.add_argument("--greetings", default="", help="话术总账 greetings.json")
    ap.add_argument("--claims", default="", help="sent_claims.jsonl（发送占位账本）")
    ap.add_argument("--apply-log", default="", help="apply_log.jsonl（投递日志）")
    ap.add_argument("--capabilities", default="", help="capabilities.jsonl（可选，能力卡→Demo profile，best-effort）")
    ap.add_argument("--out", default="demo_seed.json", help="输出文件")
    ap.add_argument("--limit", type=int, default=0, help="只导出前 N 条（0=全部）")
    ap.add_argument("--raw-max", type=int, default=2000, help="raw(JD 全文) 截断长度，0=不截断；Demo 不显示 raw，建议截断防 localStorage 爆")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    def log(*a):
        if not args.quiet:
            print(*a)

    p_judged = Path(args.judged)
    if not p_judged.exists():
        sys.exit("找不到判定结果文件：%s" % p_judged)
    judged_rows = load_json_any(p_judged)
    log("[读] 判定 %d 条 ← %s" % (len(judged_rows), p_judged))

    # --- 采集库：按 url / 岗位id 建索引，补 city、raw(jd_text) ---
    all_rows = []
    for p in args.all:
        pp = Path(p)
        if not pp.exists():
            log("[跳过] 找不到采集文件：%s" % pp)
            continue
        rows = load_json_any(pp)
        all_rows.extend(rows)
        log("[读] 采集 %d 条 ← %s" % (len(rows), pp))

    def url_keys(r):
        keys = []
        u = norm_url(pick(r, "url", "link", "job_url", "href", "详情链接", default=""))
        if u:
            keys.append("u:" + u)
        jid = extract_job_id(u) or str(pick(r, "job_id", "jobId", "id", default="") or "")
        if jid:
            keys.append("id:" + jid)
        return keys

    all_idx = build_index(all_rows, url_keys)

    # --- 话术：按 url / 岗位id 建索引 ---
    greet_idx = {}
    if args.greetings:
        pg = Path(args.greetings)
        if pg.exists():
            grows = load_json_any(pg)
            greet_idx = build_index(grows, url_keys)
            log("[读] 话术 %d 条 ← %s" % (len(grows), pg))
        else:
            log("[跳过] 找不到话术文件：%s" % pg)

    # --- 账本：谁已经发过 ---
    sent_ids, sent_urls = set(), set()
    sent_time_by_key = {}
    if args.claims:
        pc = Path(args.claims)
        if pc.exists():
            n = 0
            for r in load_jsonl(pc):
                n += 1
                key = str(pick(r, "key", "id", "job_id", "jobId", default="") or "")
                jid = key.split("|")[0].strip()
                if jid:
                    sent_ids.add(jid)
                u = norm_url(pick(r, "url", "link", default=""))
                if u:
                    sent_urls.add(u)
            log("[读] sent_claims %d 条 ← %s" % (n, pc))
        else:
            log("[跳过] 找不到 claims：%s" % pc)

    if args.apply_log:
        pa = Path(args.apply_log)
        if pa.exists():
            n = 0
            for r in load_jsonl(pa):
                n += 1
                u = norm_url(pick(r, "url", "link", "job_url", default=""))
                jid = str(pick(r, "job_id", "jobId", "id", default="") or "") or extract_job_id(u)
                ts = parse_ts(pick(r, "at", "time", "ts", "date", "sentAt", "sent_at", "created_at", "timestamp"))
                if u:
                    sent_urls.add(u)
                if jid:
                    sent_ids.add(jid)
                    if ts:
                        sent_time_by_key[jid] = ts
            log("[读] apply_log %d 条 ← %s" % (n, pa))
        else:
            log("[跳过] 找不到 apply_log：%s" % pa)

    # --- 逐条转换 ---
    used_ids = set()
    jobs = []
    for i, j in enumerate(judged_rows):
        url = norm_url(pick(j, "url", "link", "job_url", "href", default=""))
        company = str(pick(j, "company", "company_name", "companyName", "公司", "公司名", default="") or "")
        title = str(pick(j, "title", "job_name", "jobName", "job-name", "name", "岗位", "岗位名", default="") or "")

        a = all_idx.get("u:" + url) if url else None
        if a is None:
            jid0 = extract_job_id(url)
            if jid0:
                a = all_idx.get("id:" + jid0)
        a = a or {}

        if not company:
            company = str(pick(a, "company", "company_name", "companyName", "公司", "公司名", default="") or "")
        if not title:
            title = str(pick(a, "title", "job_name", "jobName", "job-name", "name", "岗位", "岗位名", default="") or "")

        # 薪资：判定里的优先（文档里已解码），没有再从采集库拿
        salary = str(pick(j, "salary", "salary_text", "薪资", default=pick(a, "salary", "salary_text", "薪资", default="")) or "")
        city = str(pick(j, "city", "location", "地点", "城市", default=pick(a, "city", "location", "地点", "城市", default="")) or "")

        raw = str(pick(a, "jd_text", "jd", "raw", "description", "job_desc", "正文", default=pick(j, "jd_text", "raw", default="")) or "")
        if args.raw_max and len(raw) > args.raw_max:
            raw = raw[: args.raw_max] + "…（已截断，全文 %d 字）" % len(raw)

        summary = str(pick(j, "summary", "brief", default=pick(a, "summary", default="")) or "")

        ratio = to_float(pick(j, "ratio", "fit", "score_ratio", "匹配度"))
        score_raw = to_float(pick(j, "score", default=None))
        if ratio is not None:
            # 文档口径：ratio ∈ [0,1]；万一是 0-100 直接当分
            score = round(ratio * 100) if ratio <= 1 else round(ratio)
        elif score_raw is not None:
            score = round(score_raw) if score_raw <= 1 else round(score_raw)
            ratio = (score / 100.0) if score_raw <= 1 else round(score_raw / 100.0, 3)
        else:
            score, ratio = 0, None

        verdict = map_verdict(pick(j, "decision", "verdict", "decision_label", default=""))
        hard_ok = pick(j, "hard_ok", "hardOk", "hard_pass", default=None)
        if hard_ok is None:
            hard_ok = True if not to_list(pick(j, "hard_hits", "hardHits", "hard_hit", "veto_hits", default=[])) else False
        hard_hits = to_list(pick(j, "hard_hits", "hardHits", "hard_hit", "veto_hits", "否决项", default=[]))
        learn = pick(j, "learn", "learnable", default="")
        at = parse_ts(pick(j, "at", "time", "judged_at", "ts", default="")) or datetime.now().strftime("%m-%d %H:%M")

        job_id = make_id(url, company, title, used_ids)
        jid_key = extract_job_id(url)

        # --- 话术 ---
        g = greet_idx.get("u:" + url) if url else None
        if g is None and jid_key:
            g = greet_idx.get("id:" + jid_key)
        g = g or {}
        text = str(pick(g, "text", "greeting", "greet", "message", "话术", default="") or "")
        followup = str(pick(g, "followup", "follow_up", "跟进", default="") or "")
        msg = None
        if text:
            msg = {
                "text": text,
                "aiText": text,
                "edited": False,
                "followup": followup,
                "at": at,
                "sentAt": None,
                "reply": False,
                "prompt": "greetings.json",
                "ms": 0,
                "tokens": 0,
            }
            if (url and url in sent_urls) or (jid_key and jid_key in sent_ids):
                msg["sentAt"] = sent_time_by_key.get(jid_key) or "已发（账本）"

        job = {
            "id": job_id,
            "url": url,
            "company": company or "（未写公司）",
            "title": title or "（未写岗位）",
            "salary": salary,
            "city": city,
            "summary": summary,
            "raw": raw,
            "verdict": verdict,
            "score": int(score),
            "ratio": ratio,
            "matched": norm_matched(pick(j, "matched", "matches", "match", default=[])),
            "gaps": norm_gaps(pick(j, "gaps", "gap", default=[])),
            "reason": build_reason(j),
            "learn": learn,
            "hardOk": bool(hard_ok),
            "hardHits": hard_hits,
            "decision": None,     # 人工决定，导入后留空，让用户在 Demo 里点
            "decidedAt": None,
            "at": at,
            "prompt": "流水线判定",
            "ms": 0,
            "tokens": 0,
            "msg": msg,
        }
        jobs.append(job)

    # 排序：投 → 待定 → 无判定 → 不投；同档 ratio 高在前
    order = {"投": 0, "待定": 1, "无判定": 2, "不投": 3}
    jobs.sort(key=lambda x: (order.get(x["verdict"], 9), -(x.get("ratio") or 0)))

    if args.limit and args.limit > 0:
        jobs = jobs[: args.limit]

    # --- 可选：能力卡 → Demo profile（best-effort，结构可能对不上，先用 --capabilities 才启用） ---
    profile = None
    if args.capabilities:
        pc = Path(args.capabilities)
        if pc.exists():
            caps = load_jsonl(pc)
            skills = []
            for c in caps:
                name = str(pick(c, "name", "title", "cap_name", "skill", "id", default="") or "")
                if not name:
                    continue
                ev = pick(c, "strong_evidence", "evidence", "spoken", default="")
                if isinstance(ev, list):
                    ev = ev[0] if ev else ""
                ev = str(ev or "")
                lv = c.get("level")
                try:
                    lv = int(lv)
                except Exception:
                    lv = 3 if pick(c, "strong_evidence", "evidence", default="") else 1
                lv = max(1, min(4, lv))
                skills.append({"name": name[:20], "level": lv, "evidence": ev, "evOk": True})
            if skills:
                profile = {
                    "name": "",
                    "headline": "",
                    "projects": [],
                    "skills": skills[:20],
                    "confirmed": True,
                    "at": datetime.now().strftime("%m-%d %H:%M"),
                    "prompt": "capabilities.jsonl",
                    "ms": 0,
                    "tokens": 0,
                }
                log("[读] 能力卡 %d 条 → profile.skills %d 项（best-effort）" % (len(caps), len(profile["skills"])))
        else:
            log("[跳过] 找不到 capabilities：%s" % pc)

    seed = {
        "_meta": {
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "source": {"judged": str(p_judged), "all": [str(p) for p in args.all], "greetings": args.greetings},
            "note": "由 adapt_export.py 生成；matched/gaps/reason/summary 优先取判定 json 里的同名字段，没有则留空",
        },
        "stats": {
            "total": len(jobs),
            "投": sum(1 for x in jobs if x["verdict"] == "投"),
            "待定": sum(1 for x in jobs if x["verdict"] == "待定"),
            "不投": sum(1 for x in jobs if x["verdict"] == "不投"),
            "无判定": sum(1 for x in jobs if x["verdict"] == "无判定"),
            "有话术": sum(1 for x in jobs if x.get("msg")),
            "已发": sum(1 for x in jobs if x.get("msg") and x["msg"].get("sentAt")),
        },
        "profile": profile,
        "jobs": jobs,
    }

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as f:
        json.dump(seed, f, ensure_ascii=False, indent=1)

    s = seed["stats"]
    log("[写] %s" % out.resolve())
    log("[统计] 共 %d 条：投 %d / 待定 %d / 不投 %d / 无判定 %d；有话术 %d；已发 %d" % (
        s["total"], s["投"], s["待定"], s["不投"], s["无判定"], s["有话术"], s["已发"]))


if __name__ == "__main__":
    main()