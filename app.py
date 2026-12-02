#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
福彩3D 推荐 —— Streamlit 网页界面

功能：
  - 展示各位楼主的推荐明细（杀三码 / 五胆 / 双胆 / 独胆）
  - 命中率回测卡片与表格
  - 按作者、类型、是否命中筛选
  - 手动触发抓取（调用 scraper.py 重新拉取并刷新）

运行：
  streamlit run app.py
"""

import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

DATA_DIR = Path(__file__).parent / "data"
CSV_PATH = DATA_DIR / "recommend.csv"
JSON_PATH = DATA_DIR / "recommend.json"
BACKTEST_PATH = DATA_DIR / "backtest.csv"

st.set_page_config(page_title="3D 推荐分析", layout="wide")


@st.cache_data
def load_records() -> pd.DataFrame:
    """读取明细数据；优先 CSV，回退 JSON。"""
    if CSV_PATH.exists():
        df = pd.read_csv(CSV_PATH, dtype={"期号": str, "推荐号": str, "开奖号": str})
        return df
    if JSON_PATH.exists():
        data = json.loads(JSON_PATH.read_text(encoding="utf-8"))
        return pd.DataFrame(data.get("records", []))
    return pd.DataFrame()


@st.cache_data
def load_backtest() -> pd.DataFrame:
    if BACKTEST_PATH.exists():
        return pd.read_csv(BACKTEST_PATH)
    return pd.DataFrame()


def run_scraper() -> tuple[bool, str]:
    """调用 scraper.py 重新抓取，返回是否成功与输出信息。"""
    try:
        result = subprocess.run(
            [sys.executable, "scraper.py"],
            capture_output=True,
            text=True,
            cwd=str(Path(__file__).parent),
            timeout=120,
        )
        ok = result.returncode == 0
        output = (result.stdout + result.stderr).strip()
        return ok, output
    except subprocess.TimeoutExpired:
        return False, "抓取超时（超过 120 秒）"
    except Exception as exc:  # noqa: BLE001
        return False, f"运行异常: {exc}"


# ---------------------------------------------------------------------------
# 页面主体
# ---------------------------------------------------------------------------
st.title("🎯 福彩3D 推荐分析")
st.caption("数据来源于乐彩论坛公开帖子，仅作个人数据分析，不构成购彩建议；彩票为随机事件。")

# 顶部操作栏
col_refresh, col_spacer = st.columns([1, 5])
with col_refresh:
    if st.button("🔄 重新抓取", help="重新访问站点拉取最新推荐并刷新页面"):
        with st.spinner("正在抓取..."):
            ok, output = run_scraper()
        st.cache_data.clear()
        if ok:
            st.success("抓取完成，数据已刷新")
        else:
            st.error("抓取失败，详见下方输出")
        with st.expander("查看抓取日志"):
            st.text(output)

records = load_records()
backtest = load_backtest()

if records.empty:
    st.warning("暂无数据，请先点击「重新抓取」。")
    st.stop()

# ---------- 命中率卡片 ----------
st.subheader("📊 命中率回测")
if not backtest.empty:
    cards = st.columns(len(backtest))
    for i, row in backtest.reset_index(drop=True).iterrows():
        with cards[i]:
            st.metric(
                label=f"{row['作者']} · {row['类型']}",
                value=row["命中率"],
                help=(
                    f"已开奖 {row['已开奖期数']} 期，"
                    f"命中 {row['命中次数']} 次，错误 {row['错误次数']} 次"
                ),
            )
    st.dataframe(backtest, use_container_width=True, hide_index=True)
else:
    st.info("暂无回测数据。")

# ---------- 筛选 ----------
st.subheader("📋 推荐明细")
c1, c2, c3, c4 = st.columns(4)

authors = ["全部"] + sorted(records["作者"].dropna().unique().tolist())
types = ["全部"] + sorted(records["类型"].dropna().unique().tolist())
judges = ["全部", "对", "错", "未开奖"]

with c1:
    f_author = st.selectbox("作者", authors)
with c2:
    f_type = st.selectbox("类型", types)
with c3:
    f_judge = st.selectbox("判定", judges)
with c4:
    f_hit = st.selectbox("是否命中", ["全部", "是", "否"])

df = records.copy()
if f_author != "全部":
    df = df[df["作者"] == f_author]
if f_type != "全部":
    df = df[df["类型"] == f_type]
if f_judge != "全部":
    df = df[df["判定"] == f_judge]
if f_hit != "全部":
    df = df[df["是否命中"] == f_hit]

# 按期号倒序展示
if "期号" in df.columns:
    df = df.sort_values("期号", ascending=False)

st.dataframe(df, use_container_width=True, hide_index=True)

# ---------- 最新一期 ----------
st.subheader("🆕 最新一期")
latest = records.sort_values("期号", ascending=False).head(5)
st.dataframe(latest, use_container_width=True, hide_index=True)
