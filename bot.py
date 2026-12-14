#!/usr/bin/env python3
"""cn-news-digest-bot — 中文资讯聚合 Telegram Bot。

Owner-locked Telegram news bot. Send a Chinese keyword and get a
fresh digest, all in Chinese (English titles are auto-translated):
  新闻   full digest (world news, GitHub trending, X trends, Weibo
         hot search, AI posts/papers/models, tech headlines, V2EX)
  国际   world news (BBC / Al Jazeera / DW RSS)
  GitHub GitHub trending (daily / weekly / monthly)
  AI     AI posts + papers + trending models
  X      X (Twitter) US trending topics
  热榜   Weibo + Baidu hot search, Bilibili popular, V2EX
  天气   3-day weather for your configured city

Configuration is via environment variables (see .env.example):
  TELEGRAM_BOT_TOKEN  required, from @BotFather
  OWNER_CHAT_ID       optional; if unset, the first /start binds owner
  CITY_NAME / CITY_LAT / CITY_LON / CITY_TZ  weather location
The token is never written to logs.
"""
import html
import json
import os
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET

import requests

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("DATA_DIR", os.path.join(BASE_DIR, "data"))
os.makedirs(DATA_DIR, exist_ok=True)
TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
if not TOKEN:
    raise SystemExit("TELEGRAM_BOT_TOKEN is not set (see .env.example)")
API = f"https://api.telegram.org/bot{TOKEN}"
STATE_PATH = os.path.join(DATA_DIR, "state.json")
OWNER_CHAT_ID = os.environ.get("OWNER_CHAT_ID", "").strip()
CITY_NAME = os.environ.get("CITY_NAME", "杭州")
CITY_LAT = float(os.environ.get("CITY_LAT", "30.27"))
CITY_LON = float(os.environ.get("CITY_LON", "120.15"))
CITY_TZ = os.environ.get("CITY_TZ", "Asia/Shanghai")
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"}


def _safe_exc_str(e):
    """One-line exception summary; the token never reaches logs."""
    msg = str(e).replace(TOKEN, "[token]")
    if len(msg) > 300:
        msg = msg[:300] + "…"
    return f"{type(e).__name__}: {msg}"


def _log_exc(prefix, e):
    print(f"{prefix}: {_safe_exc_str(e)}", flush=True)


def load_state():
    try:
        return json.load(open(STATE_PATH))
    except Exception:
        return {}


def save_state(s):
    tmp = STATE_PATH + ".tmp"
    json.dump(s, open(tmp, "w"))
    os.replace(tmp, STATE_PATH)


def api(method, **params):
    r = requests.post(f"{API}/{method}", json=params, timeout=70)
    r.raise_for_status()
    return r.json()["result"]


def send(chat_id, text):
    chunks, cur = [], ""
    for line in text.split("\n"):
        if len(cur) + len(line) + 1 > 4000:
            chunks.append(cur)
            cur = ""
        cur += line + "\n"
    if cur.strip():
        chunks.append(cur)
    for c in chunks:
        api("sendMessage", chat_id=chat_id, text=c, parse_mode="HTML",
            disable_web_page_preview=True)


# ---------------- translation (clients5 endpoint + disk cache) -------------
_TR_CACHE_PATH = os.path.join(DATA_DIR, "translate-cache.json")
_tr_cache = None


def _tr_cache_load():
    global _tr_cache
    if _tr_cache is None:
        try:
            _tr_cache = json.load(open(_TR_CACHE_PATH))
        except Exception:
            _tr_cache = {}
    return _tr_cache


def _translate_chunk(q):
    r = requests.get(
        "https://clients5.google.com/translate_a/t",
        params={"client": "dict-chrome-ex", "sl": "en", "tl": "zh-CN",
                "q": q},
        headers=UA, timeout=12)
    out = []
    for seg in r.json():
        if isinstance(seg, str):
            out.append(seg)
        elif isinstance(seg, list) and seg and isinstance(seg[0], str):
            out.append(seg[0])
    return "".join(out).strip()


def translate(text):
    if not text:
        return text
    zh = len(re.findall(r"[\u4e00-\u9fff]", text))
    if zh > len(text) * 0.4:
        return text  # already mostly Chinese
    cache = _tr_cache_load()
    if text in cache:
        return cache[text]
    try:
        parts = re.split(r"(?<=[.!?])\s+", text)
        done, buf = [], ""
        for p in parts:
            if len(buf) + len(p) > 400 and buf:
                done.append(_translate_chunk(buf))
                buf = ""
            buf = (buf + " " + p).strip()
        if buf:
            done.append(_translate_chunk(buf))
        out = " ".join(x for x in done if x).strip()
        if out:
            cache[text] = out
            try:
                json.dump(cache, open(_TR_CACHE_PATH, "w"),
                          ensure_ascii=False)
            except Exception:
                pass
            return out
    except Exception:
        pass
    return text


# ---------------- sources ---------------------------------------------------
def github_trending(since="daily", limit=8):
    r = requests.get(f"https://github.com/trending?since={since}",
                     headers=UA, timeout=20)
    r.raise_for_status()
    items = []
    for block in r.text.split('<article')[1:]:
        h2 = re.search(r"<h2.*?</h2>", block, re.S)
        m = re.search(r'href="(/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)"',
                      h2.group(0) if h2 else block)
        if not m:
            continue
        repo = m.group(1).strip("/")
        d = re.search(r'<p class="col-9[^"]*">(.*?)</p>', block, re.S)
        desc = re.sub(r"<[^>]+>", "", d.group(1)).strip() if d else ""
        desc = html.unescape(desc)
        s = re.search(r"([\d,]+) stars (?:today|this week|this month)",
                      block)
        lang = re.search(r'itemprop="programmingLanguage">([^<]+)<', block)
        items.append({"repo": repo, "desc": desc,
                      "today": s.group(1) if s else "?",
                      "lang": lang.group(1) if lang else ""})
        if len(items) >= limit:
            break
    return items


AI_KEYS = ("ai", "llm", "gpt", "claude", "gemini", "openai", "anthropic",
           "model", "agent", "neural", "machine learning", "deep learning",
           "robot", "chip", "nvidia", "semiconductor", "人工智能", "大模型")


def hacker_news(limit=6, ai_only=True):
    ids = requests.get(
        "https://hacker-news.firebaseio.com/v0/topstories.json",
        timeout=15).json()[:80]
    picked = []
    for i in ids:
        try:
            it = requests.get(
                f"https://hacker-news.firebaseio.com/v0/item/{i}.json",
                timeout=10).json()
        except Exception:
            continue
        if not it or it.get("type") != "story" or not it.get("title"):
            continue
        title = it["title"]
        if ai_only:
            low_t = title.lower()
            hit = any(k in low_t for k in AI_KEYS if k != "ai") or \
                re.search(r"\bai\b", low_t)
            if not hit:
                continue
        picked.append({"title": title,
                       "url": it.get("url") or
                       f"https://news.ycombinator.com/item?id={i}",
                       "score": it.get("score", 0)})
        if len(picked) >= limit:
            break
    return picked


def hf_papers(limit=4):
    data = requests.get("https://huggingface.co/api/daily_papers",
                        params={"limit": 30}, headers=UA, timeout=20).json()
    papers = []
    for row in data:
        p = row.get("paper") or {}
        if p.get("title"):
            papers.append({"title": p["title"],
                           "upvotes": p.get("upvotes", 0),
                           "id": p.get("id", "")})
    papers.sort(key=lambda x: x["upvotes"], reverse=True)
    return papers[:limit]


def x_trends(limit=10):
    """X (Twitter) trending topics in the US, via getdaytrends."""
    r = requests.get("https://getdaytrends.com/united-states/",
                     headers=UA, timeout=20)
    r.raise_for_status()
    items = []
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", r.text, re.S):
        m = re.search(r'class="string"[^>]*>([^<]+)</a>', row)
        if not m:
            continue
        topic = html.unescape(m.group(1)).strip()
        v = re.search(r"([\d.,]+[KM]?)\s*tweets", row)
        items.append({"topic": topic, "volume": v.group(1) if v else ""})
        if len(items) >= limit:
            break
    return items


def weibo_hot(limit=8):
    r = requests.get("https://weibo.com/ajax/side/hotSearch",
                     headers={**UA, "Referer": "https://weibo.com/"},
                     timeout=15)
    data = r.json()["data"]["realtime"]
    items = []
    for it in data:
        word = (it.get("word") or "").strip()
        if not word:
            continue
        num = it.get("num", 0)
        heat = f"{num/10000:.0f}万" if num else ""
        items.append({"word": word, "heat": heat})
        if len(items) >= limit:
            break
    return items


def baidu_hot(limit=5):
    r = requests.get("https://top.baidu.com/api/board",
                     params={"platform": "wise", "tab": "realtime"},
                     headers=UA, timeout=15)
    cards = r.json()["data"]["cards"]
    found, seen = [], set()

    def walk(node):
        if isinstance(node, dict):
            w = node.get("word")
            # skip the pinned headline (isTop) — not a real hot item
            if w and not node.get("isTop") and w not in seen:
                seen.add(w)
                found.append({"word": w, "heat": ""})
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(cards)
    return found[:limit]


def bili_popular(limit=5):
    r = requests.get("https://api.bilibili.com/x/web-interface/popular",
                     params={"ps": limit, "pn": 1}, headers=UA,
                     timeout=15)
    items = []
    for v in r.json()["data"]["list"]:
        view = v["stat"]["view"]
        vw = f"{view/10000:.0f}万" if view >= 10000 else str(view)
        items.append({"title": v["title"], "author": v["owner"]["name"],
                      "view": vw,
                      "url": f"https://www.bilibili.com/video/{v['bvid']}"})
    return items


def hf_models(limit=3):
    data = requests.get(
        "https://huggingface.co/api/models",
        params={"sort": "trendingScore", "direction": -1,
                "limit": limit}, headers=UA, timeout=15).json()
    return [{"id": m["id"], "likes": m.get("likes", 0),
             "downloads": m.get("downloads", 0)} for m in data]


_WMO = {0: "晴", 1: "多云", 2: "多云", 3: "阴", 45: "雾", 48: "雾",
        51: "毛毛雨", 53: "毛毛雨", 55: "毛毛雨", 61: "小雨", 63: "中雨",
        65: "大雨", 66: "冻雨", 67: "冻雨", 71: "小雪", 73: "中雪",
        75: "大雪", 77: "雪粒", 80: "阵雨", 81: "阵雨", 82: "暴雨",
        85: "阵雪", 86: "阵雪", 95: "雷阵雨", 96: "雷阵雨",
        99: "雷阵雨"}


def city_weather():
    r = requests.get(
        "https://api.open-meteo.com/v1/forecast",
        params={"latitude": CITY_LAT, "longitude": CITY_LON,
                "daily": "temperature_2m_max,temperature_2m_min,"
                         "precipitation_probability_max,weathercode",
                "forecast_days": 3, "timezone": CITY_TZ},
        timeout=15)
    d = r.json()["daily"]
    days = []
    for i in range(3):
        days.append({
            "date": d["time"][i][5:],
            "desc": _WMO.get(d["weathercode"][i], ""),
            "max": round(d["temperature_2m_max"][i]),
            "min": round(d["temperature_2m_min"][i]),
            "rain": d["precipitation_probability_max"][i] or 0})
    return days


def v2ex_hot(limit=5):
    data = requests.get("https://www.v2ex.com/api/topics/hot.json",
                        headers=UA, timeout=15).json()
    return [{"title": t["title"], "replies": t.get("replies", 0),
             "url": t["url"]} for t in data[:limit]]


WORLD_FEEDS = [
    ("BBC", "https://feeds.bbci.co.uk/news/world/rss.xml"),
    ("半岛电视台", "https://www.aljazeera.com/xml/rss/all.xml"),
    ("德国之声", "https://rss.dw.com/rdf/rss-en-world"),
]


def _rss_items(url, src, limit):
    r = requests.get(url, headers=UA, timeout=15)
    root = ET.fromstring(r.content)
    items = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        if title and link:
            items.append({"title": title, "url": link, "src": src})
        if len(items) >= limit:
            break
    return items


def world_news(limit=7):
    per_feed = []
    for src, url in WORLD_FEEDS:
        try:
            per_feed.append(_rss_items(url, src, limit))
        except Exception:
            per_feed.append([])
    merged, seen = [], set()
    for i in range(limit):
        for feed in per_feed:
            if i < len(feed):
                it = feed[i]
                key = re.sub(r"[^a-z0-9]+", " ",
                             it["title"].lower())[:48].strip()
                if key and key not in seen:
                    seen.add(key)
                    merged.append(it)
            if len(merged) >= limit:
                return merged
    return merged


# ---------------- digest builders -------------------------------------------
def _gh_section(lines, since, title, limit, star_word):
    try:
        gh = github_trending(since=since, limit=limit)
        lines.append(f"🔥 <b>{title}</b>")
        lines.append("")
        for n, it in enumerate(gh, 1):
            lines.append(f"{n}. <b>{html.escape(it['repo'])}</b> "
                         f"· {star_word} +{it['today']}"
                         + (f" · {html.escape(it['lang'])}" if it['lang']
                            else ""))
            if it["desc"]:
                lines.append(f"   {html.escape(translate(it['desc']))}")
            lines.append(f"   https://github.com/{it['repo']}")
        lines.append("")
    except Exception:
        lines.append(f"（{title}暂时扒不到）")
        lines.append("")


def _hn_section(lines, ai_only, title, limit):
    try:
        hn = hacker_news(limit=limit, ai_only=ai_only)
        if hn:
            lines.append(f"🤖 <b>{title}</b>" if ai_only
                         else f"🗞️ <b>{title}</b>")
            lines.append("")
            for it in hn:
                lines.append(f"• {html.escape(translate(it['title']))}"
                             f"（{it['score']} 分）")
                lines.append(f"  {html.escape(it['url'])}")
            lines.append("")
    except Exception:
        pass


def _hf_section(lines):
    try:
        papers = hf_papers()
        if papers:
            lines.append("📄 <b>AI 今日论文（Hugging Face）</b>")
            lines.append("")
            for p in papers:
                lines.append(f"• {html.escape(translate(p['title']))}"
                             f"（👍 {p['upvotes']}）")
                lines.append(f"  https://huggingface.co/papers/{p['id']}")
            lines.append("")
    except Exception:
        pass


def _v2ex_section(lines):
    try:
        topics = v2ex_hot()
        if topics:
            lines.append("🇨🇳 <b>V2EX 今日热门</b>")
            lines.append("")
            for t in topics:
                lines.append(f"• {html.escape(t['title'])}"
                             f"（{t['replies']} 回复）")
                lines.append(f"  {html.escape(t['url'])}")
            lines.append("")
    except Exception:
        pass


def _x_section(lines, limit, header=True):
    # NOTE: trend topics are mostly names/hashtags — shown untranslated
    # (machine translation garbles proper nouns), and per-topic tweet
    # volumes are dropped: the source page's volume markup does not
    # align reliably with rows, and wrong numbers are worse than none.
    try:
        trends = x_trends(limit=limit)
        if trends:
            if header:
                lines.append("🐦 <b>X 热议（美国区趋势）</b>")
                lines.append("")
            for n, t in enumerate(trends, 1):
                q = urllib.parse.quote(t["topic"])
                lines.append(f"{n}. {html.escape(t['topic'])}")
                lines.append(f"   https://x.com/search?q={q}")
            lines.append("")
    except Exception:
        pass


def _weibo_section(lines, limit, header=True):
    try:
        items = weibo_hot(limit=limit)
        if items:
            if header:
                lines.append("🔥 <b>微博热搜</b>")
                lines.append("")
            for n, it in enumerate(items, 1):
                heat = f" · {it['heat']}" if it["heat"] else ""
                q = urllib.parse.quote(it["word"])
                lines.append(f"{n}. {html.escape(it['word'])}{heat}")
                lines.append(f"   https://s.weibo.com/weibo?q={q}")
            lines.append("")
    except Exception:
        pass


def _hf_models_section(lines):
    try:
        models = hf_models()
        if models:
            lines.append("🧠 <b>热门 AI 模型（Hugging Face）</b>")
            lines.append("")
            for m in models:
                lines.append(f"• <b>{html.escape(m['id'])}</b> "
                             f"· 👍 {m['likes']} · 下载 {m['downloads']}")
                lines.append(f"  https://huggingface.co/{m['id']}")
            lines.append("")
    except Exception:
        pass


def _world_section(lines, limit=7, header=True):
    try:
        items = world_news(limit=limit)
        if items:
            if header:
                lines.append("🌍 <b>国际大事（BBC / 半岛电视台 / 德国之声）</b>")
                lines.append("")
            for it in items:
                lines.append(f"• {html.escape(translate(it['title']))}"
                             f"（{it['src']}）")
                lines.append(f"  {html.escape(it['url'])}")
            lines.append("")
    except Exception:
        pass


def digest_full():
    now = time.strftime("%m月%d日")
    lines = [f"📰 <b>{now} 新闻精选</b>", ""]
    _world_section(lines, 7)
    _gh_section(lines, "daily", f"GitHub 今日趋势榜（{now}）", 8, "今日")
    _gh_section(lines, "weekly", "GitHub 本周趋势榜", 5, "本周")
    _x_section(lines, 6)
    _weibo_section(lines, 6)
    _hn_section(lines, True, "AI 圈热帖（Hacker News）", 6)
    _hf_section(lines)
    _hf_models_section(lines)
    _hn_section(lines, False, "科技头条（Hacker News）", 5)
    _v2ex_section(lines)
    lines.append("—— cn-news-digest-bot · 口令：新闻 / 国际 / GitHub / AI / X / 热榜 / 天气")
    return "\n".join(lines)


def digest_world():
    now = time.strftime("%m月%d日")
    lines = [f"🌍 <b>国际大事（{now}）</b>", ""]
    _world_section(lines, 12, header=False)
    if len(lines) <= 2:
        lines.append("（国际新闻源暂时没扒到，稍后再试）")
    lines.append("—— cn-news-digest-bot · 来源：BBC / 半岛电视台 / 德国之声")
    return "\n".join(lines)


def digest_x():
    now = time.strftime("%m月%d日")
    lines = [f"🐦 <b>X 热议（{now} · 美国区趋势）</b>", ""]
    _x_section(lines, 12, header=False)
    lines.append("—— cn-news-digest-bot · 点链接可跳到 X 看原文")
    return "\n".join(lines)


def digest_github():
    now = time.strftime("%m月%d日")
    lines = [f"🐙 <b>GitHub 趋势（{now}）</b>", ""]
    _gh_section(lines, "daily", f"今日趋势榜（{now}）", 10, "今日")
    _gh_section(lines, "weekly", "本周趋势榜", 8, "本周")
    _gh_section(lines, "monthly", "本月趋势榜", 5, "本月")
    return "\n".join(lines)


def digest_ai():
    now = time.strftime("%m月%d日")
    lines = [f"🤖 <b>AI 资讯（{now}）</b>", ""]
    _hn_section(lines, True, "AI 圈热帖（Hacker News）", 8)
    _hf_section(lines)
    _hf_models_section(lines)
    lines.append("—— cn-news-digest-bot")
    return "\n".join(lines)


def digest_hotlist():
    now = time.strftime("%m月%d日")
    lines = [f"🔥 <b>全网热榜（{now}）</b>", ""]
    _weibo_section(lines, 10, header=True)
    try:
        items = baidu_hot(limit=5)
        if items:
            lines.append("🔍 <b>百度热搜</b>")
            lines.append("")
            for n, it in enumerate(items, 1):
                lines.append(f"{n}. {html.escape(it['word'])}")
            lines.append("")
    except Exception:
        pass
    try:
        vids = bili_popular(limit=5)
        if vids:
            lines.append("📺 <b>B站热门视频</b>")
            lines.append("")
            for v in vids:
                lines.append(f"• {html.escape(v['title'])}")
                lines.append(f"  UP主 {html.escape(v['author'])} "
                             f"· {v['view']}播放")
                lines.append(f"  {v['url']}")
            lines.append("")
    except Exception:
        pass
    _v2ex_section(lines)
    lines.append("—— cn-news-digest-bot")
    return "\n".join(lines)


def digest_weather():
    now = time.strftime("%m月%d日")
    lines = [f"🏙️ <b>{CITY_NAME} · {now}</b>", ""]
    try:
        days = city_weather()
        labels = ["今天", "明天", "后天"]
        for i, d in enumerate(days):
            lines.append(f"{labels[i]}（{d['date']}）：{d['desc']} "
                         f"{d['min']}~{d['max']}°C"
                         f" · 降雨概率 {d['rain']}%")
        lines.append("")
    except Exception:
        lines.append("（天气暂时扒不到，稍后再试）")
        lines.append("")
    lines.append("—— cn-news-digest-bot · 数据：Open-Meteo")
    return "\n".join(lines)


HELP = ("👋 我是中文资讯聚合 bot。口令：\n"
        "「<b>新闻</b>」= 全份精选（国际大事、GitHub 榜、X 热议、微博热搜、AI、"
        "科技头条、V2EX）\n"
        "「<b>国际</b>」= 国际大事（BBC / 半岛电视台 / 德国之声）\n"
        "「<b>GitHub</b>」= GitHub 趋势（日/周/月榜）\n"
        "「<b>AI</b>」= AI 板块（热帖+论文+热门模型）\n"
        "「<b>X</b>」= X 热议话题（美国区趋势）\n"
        "「<b>热榜</b>」= 微博热搜+百度热搜+B站热门+V2EX\n"
        "「<b>天气</b>」= 你配置城市的 3 天天气\n"
        "全部中文，现扒现发。")


def handle(msg, state):
    chat_id = msg["chat"]["id"]
    text = (msg.get("text") or "").strip()
    owner = int(OWNER_CHAT_ID) if OWNER_CHAT_ID else state.get("owner_chat_id")
    if text.startswith("/start"):
        if owner is None:
            state["owner_chat_id"] = chat_id
            save_state(state)
            send(chat_id, "已绑定你为唯一主人。\n" + HELP)
        elif chat_id == owner:
            send(chat_id, HELP)
        return
    if owner is not None and chat_id != owner:
        return  # strangers: silence
    low = text.lower().lstrip("/")
    job = None
    if "github" in low or "开源" in text:
        job = digest_github
    elif "热榜" in text or "热搜" in text or low == "hot":
        job = digest_hotlist
    elif "天气" in text or CITY_NAME in text or low == "weather":
        job = digest_weather
    elif low == "x" or "x新闻" in low.replace(" ", ""):
        job = digest_x
    elif "论文" in text or low == "ai" or "人工智能" in text:
        job = digest_ai
    elif "国际" in text or "世界新闻" in text or low == "world":
        job = digest_world
    elif "新闻" in text or text.startswith("/news"):
        job = digest_full
    if job is not None:
        send(chat_id, "稍等，正在现扒最新新闻…")
        try:
            send(chat_id, job())
        except Exception as e:
            _log_exc("digest failed", e)
            send(chat_id, "这次扒失败了，稍后再试一次。")
    elif text:
        send(chat_id, HELP)


def main():
    state = load_state()
    offset = state.get("offset", 0)
    print("bot started", flush=True)
    fails = 0
    while True:
        try:
            updates = api("getUpdates", offset=offset, timeout=50,
                          allowed_updates=["message"])
            fails = 0
            for u in updates:
                offset = u["update_id"] + 1
                state["offset"] = offset
                save_state(state)
                if "message" in u:
                    handle(u["message"], state)
        except Exception as e:
            # 401 = invalid token: exit code 2, supervisor backs off.
            if (isinstance(e, requests.exceptions.HTTPError)
                    and e.response is not None
                    and e.response.status_code == 401):
                print("FATAL: Telegram 401 Unauthorized (token 无效), exiting",
                      flush=True)
                raise SystemExit(2)
            # Exponential backoff (5s -> 300s cap) on network errors.
            fails += 1
            wait = min(5 * (2 ** (fails - 1)), 300)
            print(f"poll failed {fails} time(s), retry in {wait}s: "
                  f"{_safe_exc_str(e)}", flush=True)
            time.sleep(wait)


if __name__ == "__main__":
    # Restart polling in-process on unexpected crashes;
    # SystemExit (401) propagates to the supervisor.
    while True:
        try:
            main()
        except SystemExit:
            raise
        except Exception as e:
            _log_exc("main crashed, restarting", e)
            time.sleep(5)
