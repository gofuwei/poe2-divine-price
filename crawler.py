#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
DD373 流放之路2(国际服) 赛季 神圣石
自动无头浏览器拿 Cookie → 抓取极速收货 → 只取最高收购价
显示：1个 = X 元
成功追加 history.json，失败直接报错退出，不沿用旧值
"""

import json
import os
import re
import sys
import time
from datetime import datetime, timezone, timedelta

import requests
from playwright.sync_api import sync_playwright

# ============ 配置 ============
TARGET_URL = (
    "https://www.dd373.com/s-3hcpqw-bwgvrk-6kjtkd-0-0-0-8rknmp-0-1-0-0-0-1-0-0-1.html"
)
DATA_FILE = "data.json"
HISTORY_FILE = "history.json"
TZ = timezone(timedelta(hours=8))
# ==============================


def log(msg):
    print(f"[{datetime.now(TZ).strftime('%H:%M:%S')}] {msg}", flush=True)


def get_cookies():
    log("启动无头浏览器获取 Cookie ...")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            )
        )
        page = context.new_page()
        page.goto("https://www.dd373.com/", wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(5000)
        cookies = context.cookies()
        browser.close()

    cookie_dict = {c["name"]: c["value"] for c in cookies}
    log(f"拿到 {len(cookie_dict)} 个 Cookie")
    return cookie_dict


def fetch_page():
    cookies = get_cookies()
    cookie_str = "; ".join(f"{k}={v}" for k, v in cookies.items())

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
    if resp.status_code != 200:
        raise RuntimeError(f"HTTP 状态码异常: {resp.status_code}")
    return resp.text


def parse_highest_buyback(html):
    """
    只找“极速收货”区域，抓 1元=N个，换算 1个=1/N元，取最高单价。
    N 越小代表商家收购单价越高。
    """
    idx = html.find("极速收货")
    if idx == -1:
        raise ValueError("页面中未找到“极速收货”字样（可能被拦截或页面结构变化）")

    window = html[idx: idx + 15000]
    pattern = re.compile(r"1\s*元\s*[=＝]\s*([\d,.]+)\s*(?:个|神圣石)?")
    raw_matches = pattern.findall(window)

    prices = []
    for m in raw_matches:
        try:
            n = float(m.replace(",", ""))
        except ValueError:
            continue
        if n > 0:
            prices.append((1.0 / n, n))

    if not prices:
        raise ValueError("“极速收货”区域内未匹配到 1元=N个 格式")

    best_price, best_ratio = max(prices, key=lambda x: x[0])
    return round(best_price, 8), best_ratio


def load_history():
    if not os.path.exists(HISTORY_FILE):
        return []
    try:
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            return data
    except Exception as e:
        log(f"读取 history.json 失败，按空处理: {e}")
    return []


def save_history(history):
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=2)


def main():
    now = datetime.now(TZ)
    result = {
        "updated_at": now.isoformat(),
        "unit": "CNY per 1 Divine",
        "server_scope": "POE2 / 国际服 / 赛季",
        "dd373": {
            "price_per_divine": None,
            "max_ratio": None,
            "display": None,
            "stale": True,
            "last_success_at": None,
        },
        "errors": [],
    }

    history = load_history()

    try:
        html = fetch_page()
        price, ratio = parse_highest_buyback(html)

        display = f"1个 = {price:.6f} 元"
        result["dd373"]["price_per_divine"] = price
        result["dd373"]["max_ratio"] = ratio
        result["dd373"]["display"] = display
        result["dd373"]["stale"] = False
        result["dd373"]["last_success_at"] = result["updated_at"]

        history.append({
            "ts": int(time.time()),
            "time": result["updated_at"],
            "date": now.strftime("%Y-%m-%d"),
            "price": price,
            "raw_ratio": ratio,
            "display": display,
        })
        save_history(history)
        log(f"抓取成功：{display}（最高收购比例 1元={ratio}个）")

    except Exception as e:
        result["errors"].append(f"{type(e).__name__}: {e}")
        log(f"抓取失败（不沿用旧值）: {e}")

    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    if result["errors"]:
        log("错误已写入 data.json，本次任务标红失败")
        sys.exit(1)

    log(f"完成：已写入 {DATA_FILE} 和 {HISTORY_FILE}")


if __name__ == "__main__":
    main()
