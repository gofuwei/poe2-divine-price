#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
DD373 流放之路2(国际服) 赛季 神圣石
自动用无头浏览器获取 Cookie → 抓取极速收货 → 取最高价 → 显示 1个=多少元
失败直接报错，不沿用旧值
输出: data.json
"""

import json
import re
import sys
from datetime import datetime, timezone, timedelta

import requests
from playwright.sync_api import sync_playwright

# ============ 配置 ============
TARGET_URL = "https://www.dd373.com/s-3hcpqw-bwgvrk-6kjtkd-0-0-0-8rknmp-0-1-0-0-0-1-0-0-1.html"
OUTPUT_FILE = "data.json"
# ==============================


def log(msg):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def get_cookies():
    """启动无头浏览器访问 DD373 首页，自动拿 WAF 信任 Cookie（不落地保存）。"""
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
        page.wait_for_timeout(5000)  # 等待 WAF JS 挑战完成并写入 Cookie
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
    在“极速收货”附近抓所有 1元=N个 的比例，
    换算成 1个 = 1/N 元，取最高单价。
    """
    idx = html.find("极速收货")
    if idx == -1:
        raise ValueError("页面中未找到“极速收货”字样（Cookie可能失效被拦截，或页面结构变化）")

    window = html[idx: idx + 12000]
    pattern = re.compile(r"1\s*元\s*[=＝]\s*([\d,.]+)\s*个")
    raw_matches = pattern.findall(window)

    prices = []
    for m in raw_matches:
        try:
            n = float(m.replace(",", ""))
        except ValueError:
            continue
        if n > 0:
            prices.append(1.0 / n)  # 1个 = 多少元

    if not prices:
        raise ValueError("“极速收货”区域内未匹配到有效的 1元=N个 比例")

    max_price = max(prices)  # 1个神圣石的最高收购价（元）
    return round(max_price, 6)


def main():
    result = {
        "updated_at": datetime.now(timezone(timedelta(hours=8))).isoformat(),
        "unit": "CNY per 1 Divine",
        "server_scope": "POE2 / 国际服 / 赛季",
        "dd373": {
            "price_per_divine": None,
            "display": None,
            "stale": True,
            "last_success_at": None,
        },
        "errors": [],
    }

    try:
        html = fetch_page()
        price = parse_highest_buyback(html)

        result["dd373"]["price_per_divine"] = price
        result["dd373"]["display"] = f"1个 = {price} 元"
        result["dd373"]["stale"] = False
        result["dd373"]["last_success_at"] = result["updated_at"]
        log(f"成功：1个 = {price} 元")

    except Exception as e:
        result["errors"].append(f"{type(e).__name__}: {e}")
        log(f"抓取失败（按你的要求直接报错，不沿用旧值）: {e}")

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    log(f"已写入 {OUTPUT_FILE}")

    # 失败时让 GitHub Actions 直接标红报错
    if result["errors"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
