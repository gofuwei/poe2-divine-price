#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
DD373 流放之路2(国际服) 赛季 神圣石
无头浏览器拿 Cookie → 抓取极速收货 → 取最高价 → 1个=X元
追加 history.json → 生成 chart.svg 曲线 → 更新 README.md
失败直接报错，不沿用旧值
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
TARGET_URL = "https://www.dd373.com/s-3hcpqw-bwgvrk-6kjtkd-0-0-0-8rknmp-0-1-0-0-0-1-0-0-1.html"
DATA_FILE = "data.json"
HISTORY_FILE = "history.json"
CHART_FILE = "chart.svg"
README_FILE = "README.md"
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
    idx = html.find("极速收货")
    if idx == -1:
        raise ValueError("页面中未找到“极速收货”字样（Cookie可能失效或页面结构变化）")

    window = html[idx: idx + 12000]
    pattern = re.compile(r"1\s*元\s*[=＝]\s*([\d,.]+)\s*个")
    raw_matches = pattern.findall(window)

    best_ratio = None
    best_price = None
    for m in raw_matches:
        try:
            n = float(m.replace(",", ""))
        except ValueError:
            continue
        if n <= 0:
            continue
        price = 1.0 / n  # 1个 = 1/N 元
        if best_price is None or price > best_price:
            best_price = price
            best_ratio = n

    if best_price is None:
        raise ValueError("“极速收货”区域内未匹配到有效的 1元=N个 比例")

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


def esc(s):
    return (
        str(s)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def generate_chart(history):
    """生成 chart.svg 折线图（纯 Python，不依赖 matplotlib）"""
    W, H = 960, 420
    L, R, T, B = 80, 30, 50, 65
    plot_w = W - L - R
    plot_h = H - T - B

    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        '<style>text{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Microsoft YaHei","PingFang SC",sans-serif;}</style>',
        f'<text x="{L}" y="28" font-size="16" font-weight="600" fill="#111827">DD373 · PoE2国际服赛季 · 神圣石极速收货最高收购价（元/个）</text>',
    ]

    points = []
    for item in history:
        ts = item.get("ts")
        price = item.get("price")
        if ts is not None and price is not None:
            points.append((int(ts), float(price)))

    if not points:
        svg.append(f'<text x="{W/2}" y="{H/2}" text-anchor="middle" font-size="14" fill="#6b7280">暂无历史数据</text>')
        svg.append("</svg>")
        return "\n".join(svg)

    points.sort(key=lambda x: x[0])

    min_ts = points[0][0]
    max_ts = points[-1][0]
    prices = [p[1] for p in points]
    min_p, max_p = min(prices), max(prices)

    if max_p == min_p:
        pad = max(abs(max_p) * 0.05, 0.0001)
        y_min, y_max = min_p - pad, max_p + pad
    else:
        pad = (max_p - min_p) * 0.12
        y_min, y_max = min_p - pad, max_p + pad

    def map_x(ts):
        if max_ts == min_ts:
            return L + plot_w / 2
        return L + (ts - min_ts) / (max_ts - min_ts) * plot_w

    def map_y(p):
        return T + plot_h - (p - y_min) / (y_max - y_min) * plot_h

    # 水平网格 + Y轴刻度
    y_ticks = 5
    for i in range(y_ticks + 1):
        val = y_min + (y_max - y_min) * i / y_ticks
        y = map_y(val)
        svg.append(
            f'<line x1="{L}" y1="{y:.1f}" x2="{W-R}" y2="{y:.1f}" stroke="#e5e7eb" stroke-width="1"/>'
        )
        label = f"{val:.6f}".rstrip("0").rstrip(".")
        svg.append(
            f'<text x="{L-10}" y="{y+4:.1f}" text-anchor="end" font-size="11" fill="#6b7280">{label}</text>'
        )

    # 坐标轴
    svg.append(f'<line x1="{L}" y1="{T}" x2="{L}" y2="{T+plot_h}" stroke="#9ca3af" stroke-width="1"/>')
    svg.append(f'<line x1="{L}" y1="{T+plot_h}" x2="{W-R}" y2="{T+plot_h}" stroke="#9ca3af" stroke-width="1"/>')

    # X轴时间刻度（首、中、尾）
    x_indices = sorted(set([0, len(points) // 2, len(points) - 1]))
    for idx in x_indices:
        ts, _ = points[idx]
        dt = datetime.fromtimestamp(ts, TZ)
        x = map_x(ts)
        svg.append(
            f'<line x1="{x:.1f}" y1="{T+plot_h}" x2="{x:.1f}" y2="{T+plot_h+5}" stroke="#9ca3af"/>'
        )
        svg.append(
            f'<text x="{x:.1f}" y="{T+plot_h+22}" text-anchor="middle" font-size="11" fill="#6b7280">{dt.strftime("%m-%d %H:%M")}</text>'
        )

    coords = [(map_x(ts), map_y(p)) for ts, p in points]
    polyline_points = " ".join(f"{x:.1f},{y:.1f}" for x, y in coords)

    # 面积填充
    area_points = (
        f"{coords[0][0]:.1f},{T+plot_h:.1f} "
        + polyline_points
        + f" {coords[-1][0]:.1f},{T+plot_h:.1f}"
    )
    svg.append(
        f'<polygon points="{area_points}" fill="#3b82f6" fill-opacity="0.10"/>'
    )

    # 折线
    if len(coords) >= 2:
        svg.append(
            f'<polyline points="{polyline_points}" fill="none" stroke="#2563eb" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"/>'
        )

    # 数据点（点少时全画，点多时只画最新点避免糊）
    if len(coords) <= 60:
        for x, y in coords:
            svg.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.8" fill="#2563eb"/>')

    # 最新点高亮 + 数值
    lx, ly = coords[-1]
    last_ts, last_price = points[-1]
    svg.append(f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="5" fill="#ef4444" stroke="#ffffff" stroke-width="1.5"/>')

    latest_text = f"最新：1个 = {last_price:.6f} 元"
    anchor = "end" if lx > W - 220 else "start"
    text_x = lx - 10 if anchor == "end" else lx + 10
    svg.append(
        f'<text x="{text_x:.1f}" y="{max(ly-12, T+14):.1f}" text-anchor="{anchor}" font-size="12" font-weight="600" fill="#dc2626">{esc(latest_text)}</text>'
    )

    svg.append("</svg>")
    return "\n".join(svg)


def write_readme(result):
    ok = not result["errors"]
    latest = result["dd373"].get("display")
    updated = result["updated_at"]

    lines = [
        "# DD373 PoE2 国际服赛季 · 神圣石收购价",
        "",
        f"- **状态**：{'✅ 抓取成功' if ok else '❌ 最近一次抓取失败'}",
        f"- **更新时间**：{updated}",
        f"- **当前价格**：{latest if latest else '暂无（本次失败，不沿用旧值）'}",
        "",
        "![神圣石收购价曲线](./chart.svg)",
        "",
        "---",
        "",
        "由 GitHub Actions + cron-job.org 自动抓取并更新。",
        "历史数据见 [`history.json`](./history.json)，单次快照见 [`data.json`](./data.json)。",
    ]

    if not ok:
        lines.extend(["", "### 最近一次错误"])
        lines.append("```text")
        lines.extend(result["errors"])
        lines.append("```")

    with open(README_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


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
    chart_generated = False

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
            "price": price,
            "raw_ratio": ratio,
            "display": display,
        })
        save_history(history)
        log(f"成功：{display}（最高比例 1元={ratio}个）")

    except Exception as e:
        result["errors"].append(f"{type(e).__name__}: {e}")
        log(f"抓取失败（不沿用旧值）: {e}")

    # 生成曲线（失败时若已有历史，仍画历史；但不会把失败写成价格点）
    try:
        with open(CHART_FILE, "w", encoding="utf-8") as f:
            f.write(generate_chart(history))
        chart_generated = True
    except Exception as e:
        log(f"生成 chart.svg 失败: {e}")
        result["errors"].append(f"ChartError: {e}")

    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    write_readme(result)
    log(f"已写入 {DATA_FILE} / {HISTORY_FILE} / {CHART_FILE} / {README_FILE}")

    # 失败时让 Actions 直接标红报错
    if result["errors"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
