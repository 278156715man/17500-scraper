#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
抓取乐彩论坛楼主的福彩3D推荐：
  1. 小乖鱼 —— 百位杀三码  (tid=12308979)
  2. 一帆顺风 —— 百位五胆  (tid=10840942)
  3. 3D聪明一休哥 —— 双胆 / 独胆 (tid=10202968)

输出：
  data/recommend.csv  汇总表（CSV，UTF-8-SIG，Excel 可直接打开）
  data/recommend.json 结构化 JSON

说明：
  - 页面编码为 GBK，需按 GBK 解码。
  - 五胆号码中夹有 <font color="Red"> 标签，先去标签再提取数字。
  - 双胆/独胆按开奖号三个数字是否含胆判定（非只看百位）。
  - 未开奖期号开奖号记为空。
  - 本脚本仅用于个人数据分析，不构成任何购彩建议；彩票为随机事件。
"""

import csv
import json
import re
import socket
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup

# ---------------------------------------------------------------------------
# 配置：两位楼主的帖子
# ---------------------------------------------------------------------------
THREADS = [
    {
        "author": "小乖鱼",
        "topic": "百位杀三码",
        "tid": "12308979",
        # 杀三码：期号 杀码；开奖号部分可选（最新一期楼主尚未填开奖号）
        "pattern": re.compile(
            r"(\d{3})期《小乖鱼》百位杀三码\s*(\d{3})(?:\s*开奖号(\S{1,12}))?"
        ),
        "mode": "bai",  # 按百位判定
    },
    {
        "author": "一帆顺风",
        "topic": "百位五胆",
        "tid": "10840942",
        # 五胆：期号 胆码(0-9 共5个) 开奖号；号码先去 HTML 标签
        "pattern": re.compile(
            r"(\d{3})期【一帆顺风】看百位五胆\s*([0-9]{5})\s*开奖号(\S{1,12})"
        ),
        "mode": "bai",
    },
    {
        "author": "3D聪明一休哥",
        "topic": "双胆/独胆",
        "tid": "10202968",
        # 双胆两位 + 独胆一位 + 开奖号；一条记录拆成双胆、独胆两条
        "pattern": re.compile(
            r"(\d{3})期【3D聪明一休哥】双胆\s*([0-9]{2})必下号\s*独胆\s*([0-9])\s*开奖号(\S{1,12})"
        ),
        "mode": "digits",
    },
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0 Safari/537.36"
    )
}

BASE_URL = "https://bbs.17500.cn/forum.php?mod=viewthread&tid={tid}"
DATA_DIR = Path(__file__).parent / "data"

# ---------------------------------------------------------------------------
# DNS 绕过：GitHub Runner 等环境下 bbs.17500.cn 被 DNS 污染解析到 127.0.0.1，
# 这里打补丁 socket.getaddrinfo，把域名固定映射到真实服务器 IP，直连建连
# （TLS 的 Host/SNI 仍为原域名）。若站点更换 IP，更新 HOST_IP 即可；
# 留空则走系统 DNS。
# ---------------------------------------------------------------------------
HOST = "bbs.17500.cn"
HOST_IP = "220.181.166.15"

_orig_getaddrinfo = socket.getaddrinfo


def _fixed_getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
    if host == HOST and HOST_IP:
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (HOST_IP, port))]
    return _orig_getaddrinfo(host, port, family, type, proto, flags)


socket.getaddrinfo = _fixed_getaddrinfo

# 复用会话；直连 IP 场景下跳过证书校验（SNI 仍为原域名）
SESSION = requests.Session()
SESSION.headers.update(HEADERS)
SESSION.verify = False


def fetch_page(tid: str, retries: int = 3) -> str:
    """请求帖子页面，按 GBK 解码返回 HTML 文本。"""
    url = BASE_URL.format(tid=tid)
    for attempt in range(1, retries + 1):
        try:
            resp = SESSION.get(url, timeout=20)
            resp.encoding = "gbk"
            resp.raise_for_status()
            text = resp.text
            if len(text) > 1000:  # 空响应 / 限流页视为失败，重试
                return text
            raise requests.RequestException("返回内容为空或被限流")
        except requests.RequestException as exc:
            print(f"  [重试 {attempt}/{retries}] 请求失败: {exc}")
            time.sleep(2 * attempt)
    raise RuntimeError(f"帖子 {tid} 多次请求失败")


def judge_hit(record: dict, mode: str = "bai") -> None:
    """按各自规则判定单条是否命中，写回记录。

    规则：
      - 杀三码（bai）：开奖百位 不在 被杀号码集合里 → 命中（对）
      - 五胆（bai）：  开奖百位 在 给出胆码集合里   → 命中（对）
      - 双胆/独胆（digits）：开奖号三个数字里含给出的胆码 → 命中（对）
    未开奖（开奖号为空）：命中留空，不计入统计。
    """
    draw = record["开奖号"]
    if not draw or len(draw) < 1:
        record["百位"] = ""
        record["是否命中"] = ""
        record["判定"] = "未开奖"
        return

    bai = draw[0]  # 开奖号百位
    record["百位"] = bai
    pick = record["推荐号"]

    if mode == "digits":
        hit = any(d in draw for d in pick)  # 开奖三码含胆即中
    elif record["类型"] == "百位杀三码":
        hit = bai not in pick  # 百位不在被杀号里 → 对
    else:  # 百位五胆
        hit = bai in pick  # 百位在胆码里 → 对

    record["是否命中"] = "是" if hit else "否"
    record["判定"] = "对" if hit else "错"


def backtest(records: list[dict]) -> list[dict]:
    """按作者+类型回测命中率，返回统计汇总列表。"""
    groups: dict[str, list[dict]] = {}
    for r in records:
        key = (r["作者"], r["类型"])
        groups.setdefault(key, []).append(r)

    summary = []
    for (author, topic), items in groups.items():
        # 只统计已开奖、有判定结果的期号
        settled = [r for r in items if r["是否命中"] in ("是", "否")]
        total = len(settled)
        hits = sum(1 for r in settled if r["是否命中"] == "是")
        rate = f"{hits / total * 100:.1f}%" if total else "—"
        summary.append(
            {
                "作者": author,
                "类型": topic,
                "已开奖期数": total,
                "命中次数": hits,
                "错误次数": total - hits,
                "命中率": rate,
            }
        )
    summary.sort(key=lambda s: (s["作者"], s["类型"]))
    return summary


def strip_font_tags(html: str) -> str:
    """去掉 <font ...>...</font> 标签，保留标签内文字。"""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.find_all("font"):
        tag.unwrap()
    return str(soup)


def _clean_draw(draw: str | None) -> str:
    """未开奖（？？？/***、含问号，或根本没有开奖号）记为空。"""
    if not draw:
        return ""
    if "?" in draw or "？" in draw or "*" in draw:
        return ""
    return draw


def parse_thread(thread: dict) -> list[dict]:
    """解析单个帖子，返回记录列表。"""
    html = fetch_page(thread["tid"])
    text = strip_font_tags(html)

    records = []
    seen = set()
    mode = thread.get("mode", "bai")

    if mode == "digits":
        # 一条含双胆两位、独胆一位，拆成两条：双胆、独胆
        for match in thread["pattern"].finditer(text):
            issue, shuang, du, draw = match.group(1), match.group(2), match.group(3), match.group(4)
            draw = _clean_draw(draw)
            if issue in seen:
                continue
            seen.add(issue)
            records.append(
                {
                    "期号": issue,
                    "作者": thread["author"],
                    "类型": "双胆",
                    "推荐号": shuang,
                    "开奖号": draw,
                    "百位": "",
                    "是否命中": "",
                    "判定": "",
                    "帖子tid": thread["tid"],
                }
            )
            records.append(
                {
                    "期号": issue,
                    "作者": thread["author"],
                    "类型": "独胆",
                    "推荐号": du,
                    "开奖号": draw,
                    "百位": "",
                    "是否命中": "",
                    "判定": "",
                    "帖子tid": thread["tid"],
                }
            )
    else:
        for match in thread["pattern"].finditer(text):
            issue, pick, draw = match.group(1), match.group(2), match.group(3)
            draw = _clean_draw(draw)
            if issue in seen:
                continue
            seen.add(issue)
            records.append(
                {
                    "期号": issue,
                    "作者": thread["author"],
                    "类型": thread["topic"],
                    "推荐号": pick,
                    "开奖号": draw,
                    "百位": "",
                    "是否命中": "",
                    "判定": "",
                    "帖子tid": thread["tid"],
                }
            )

    # 按期号升序
    records.sort(key=lambda r: r["期号"])
    for r in records:
        judge_hit(r, mode)
    return records


def save_outputs(all_records: list[dict], summary: list[dict]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    # CSV（UTF-8-SIG 让 Excel 中文不乱码）
    csv_path = DATA_DIR / "recommend.csv"
    fields = [
        "期号", "作者", "类型", "推荐号", "开奖号", "百位",
        "是否命中", "判定", "帖子tid",
    ]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(all_records)

    # 回测汇总 CSV
    summary_path = DATA_DIR / "backtest.csv"
    s_fields = ["作者", "类型", "已开奖期数", "命中次数", "错误次数", "命中率"]
    with summary_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=s_fields)
        writer.writeheader()
        writer.writerows(summary)

    # JSON
    json_path = DATA_DIR / "recommend.json"
    json_path.write_text(
        json.dumps({"records": all_records, "backtest": summary},
                   ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"已保存: {csv_path}")
    print(f"已保存: {summary_path}")
    print(f"已保存: {json_path}")


def main() -> None:
    all_records: list[dict] = []
    for thread in THREADS:
        print(f"抓取 {thread['author']}（{thread['topic']}）...")
        records = parse_thread(thread)
        print(f"  解析到 {len(records)} 条")
        all_records.extend(records)
        time.sleep(1)  # 礼貌延时，避免频繁请求

    # 校验 1：一条都没抓到，判定抓取失败（页面结构变化 / 被限流 / IP 失效等）
    if not all_records:
        raise SystemExit("❌ 抓取失败：未解析到任何记录，请检查站点可达性、IP 或页面结构")

    summary = backtest(all_records)

    # 校验 2：与上次已保存数据比对，判断是否有新数据
    changed = _data_changed(all_records)
    save_outputs(all_records, summary)

    if changed:
        print("\n✅ 检测到数据有更新")
    else:
        print("\nℹ️ 本次无新数据，与上次记录一致（可能本期尚未更新）")

    # 回测汇总
    print("\n===== 命中率回测 =====")
    for s in summary:
        print(
            f"{s['作者']:<5} {s['类型']:<7} 已开奖 {s['已开奖期数']} 期  "
            f"命中 {s['命中次数']} 错 {s['错误次数']}  命中率 {s['命中率']}"
        )

    # 控制台预览
    print("\n===== 汇总预览 =====")
    for r in all_records:
        print(
            f"{r['期号']}  {r['作者']:<5} {r['类型']:<7} "
            f"推荐 {r['推荐号']:<5} 开奖 {r['开奖号'] or '--'}  "
            f"判定 {r['判定'] or '--'}"
        )


def _data_changed(records: list[dict]) -> bool:
    """与上一次保存的 recommend.json 比对，判断明细是否有变化。

    首次运行（无历史文件）视为有变化。
    仅比较关键字段：期号/作者/类型/推荐号/开奖号/判定。
    """
    json_path = DATA_DIR / "recommend.json"
    if not json_path.exists():
        return True

    try:
        old = json.loads(json_path.read_text(encoding="utf-8"))
        old_records = old.get("records", [])
    except (json.JSONDecodeError, OSError):
        return True

    def key(r: dict) -> tuple:
        return (
            r.get("期号"), r.get("作者"), r.get("类型"),
            r.get("推荐号"), r.get("开奖号"), r.get("判定"),
        )

    return [key(r) for r in records] != [key(r) for r in old_records]


if __name__ == "__main__":
    main()
