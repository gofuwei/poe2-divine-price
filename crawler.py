#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
DD373 流放之路2(国际服)神圣石 · 极速收货收购价 定时抓取
输出: data.json
"""

import json
import os
import re
import statistics
import time
from datetime import datetime, timezone, timedelta

import requests
from playwright.sync_api import sync_playwright

# ============ 可调参数 ============
TARGET_URL = "https://www.dd373.com/s-3hcpqw-bwgvrk-nxspw7-0-0-0-8rknmp-0-1-0-0-0-1-0-3-1.html"
COOKIE_FILE = "dd373_cookies.json"
COOKIE_MAX_AGE = 3000
RATIO_MIN = 1
RATIO_MAX = 10000
OUTPUT_FILE = "data.json"
# ===================================


def log(msg):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def get_cookies():
    if os.path.exists(COOKIE_FILE):
        try:
            with open(COOKIE_FILE, "r", encoding="utf-8") as f:
                cached = json.load(f)
            if time.time() - cached.get("ts", 0) < COOKIE_MAX_AGE:
                log("复用缓存的 Cookie")
                return cached["cookies"]
        except Exception:
            pass

    log("启动无头浏览器获取 Cookie ...")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context()
        page = ctx.new_page()
        page.goto("https://www.dd373.com/", wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(4000)
        all_cookies = ctx.cookies()
        browser.close()

    keep_names = {"acw_tc", "cdn_sec_tc", "acw_sc__v2", "acw_sc__v3"}
    filtered = [c for c in all_cookies if c.get("name") in keep_names]
    if not filtered:
        filtered = [c for c in all_cookies if "dd373.com" in c.get("domain", "")]

    with open(COOKIE_FILE, "w", encoding="utf-8") as f:
        json.dump({"ts": time.time(), "cookies": filtered}, f)
    log(f"已缓存 {len(filtered)} 个 Cookie")
    return filtered


def fetch_page():
    cookies = get_cookies()
    cookie_str = "; ".join(f'{c["name"]}={c["value"]}' for c in cookies)

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
        "Referer": "https://www.dd373.com/",
        "Cookie": cookie_str,
        "Accept-Language": "zh-CN,zh;q=0.9",
    }

    resp = requests.get(TARGET_URL, headers=headers, timeout=30)
    log(f"HTTP {resp.status_code}，响应长度 {len(resp.text)}")
    return resp.text


def parse_buyback(html):
    idx = html.find("极速收货")
    if idx == -1:
        log("页面中未找到“极速收货”字样")
        return None, []

    window = html[idx: idx + 8000]
    pattern = re.compile(r"1\s*元\s*[=＝]\s*([\d,.]+)\s*个")
    raw_matches = pattern.findall(window)

    ratios = []
    for m in raw_matches:
        try:
            v = float(m.replace(",", ""))
        except ValueError:
            continue
        if RATIO_MIN <= v <= RATIO_MAX:
            ratios.append(v)

    if not ratios:
        log("窗口内未匹配到有效比例")
        return None, []

    ratios.sort()
    median_ratio = statistics.median(ratios)
    buyback = round(1000.0 / median_ratio, 2)
    log(f"匹配到 {len(ratios)} 个比例，中位数 {median_ratio}，换算 buyback = {buyback}")
    return buyback, ratios


def main():
    result = {
        "updated_at": datetime.now(timezone(timedelta(hours=8))).isoformat(),
        "unit": "CNY per 1000 Divine",
        "server_scope": "POE2 / 国际服 / 赛季（普通）",
        "dd373": {
            "buyback": None,
            "ratio_count": 0,
            "stale": False,
            "last_success_at": None,
        },
        "errors": [],
    }

    try:
        html = fetch_page()
        buyback, ratios = parse_buyback(html)

        if buyback is not None:
            result["dd373"]["buyback"] = buyback
            result["dd373"]["ratio_count"] = len(ratios)
            result["dd373"]["last_success_at"] = result["updated_at"]
        else:
            result["dd373"]["stale"] = True
            result["errors"].append("未能从页面中提取到极速收货比例")

    except Exception as e:
        result["dd373"]["stale"] = True
        result["errors"].append(f"{type(e).__name__}: {e}")
        log(f"抓取异常: {e}")

    if result["dd373"]["buyback"] is None and os.path.exists(OUTPUT_FILE):
        try:
            with open(OUTPUT_FILE, "r", encoding="utf-8") as f:
                old = json.load(f)
            old_buyback = old.get("dd373", {}).get("buyback")
            if old_buyback is not None:
                result["dd373"]["buyback"] = old_buyback
                result["dd373"]["last_success_at"] = old.get("dd373", {}).get("last_success_at")
                log(f"沿用上次成功值: {old_buyback}")
        except Exception:
            pass

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    log(f"已写入 {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
