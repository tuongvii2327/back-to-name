"""Streamlit app: run the nesting solver, view the cutting plan, check it, compare configs.

uv sync --group app --group ml
uv run streamlit run app/streamlit_app.py
"""

import json
import sys
import time
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.render import layoutDxf, layoutSvg  # noqa: E402
from nesting_core.check import check  # noqa: E402
from nesting_core.output import _formatNumbers  # noqa: E402
from nesting_core.preprocess import loadProblem  # noqa: E402
from nesting_core.strategies import STRATEGY_MODULES, getStrategy  # noqa: E402

TRAIN_DIR = ROOT / "data" / "raw" / "train"
RESULTS_CSV = ROOT / "results" / "bench_results.csv"
MODES = {
    "Nhanh (tham lam B)": ("greedy_b", {}),
    "Có AI gợi ý (Model 1 + 2)": ("ai_select", {}),
    "Tối ưu (song song A / B / lai)": ("portfolio", {}),
    "Tuỳ chỉnh": None,
}
FABRIC_PRICE_PER_M2 = 60_000  # VND, only for the savings estimate shown to the user

st.set_page_config(page_title="Xếp sơ đồ cắt vải", layout="wide")
st.title("Xếp sơ đồ cắt vải")
st.info(
    "ℹ️ Sơ đồ do thuật toán và mô hình AI tạo ra (nội dung do AI tạo). Người dùng kiểm tra và có thể bỏ bớt bộ "
    "trước khi xuất; mọi kết quả đều qua bộ kiểm tra hình học trước khi tải về."
)

tab_run, tab_bench = st.tabs(["Chạy solver", "Dashboard benchmark"])

with tab_run:
    left, right = st.columns([1, 3])
    with left:
        upload = st.file_uploader("File đề (JSON)", type="json")
        samples = sorted(p.name for p in TRAIN_DIR.glob("set_*.json"))[:200]
        sample = st.selectbox("…hoặc chọn file mẫu", ["(không)"] + samples)
        mode = st.radio("Chế độ", list(MODES))
        if MODES[mode] is None:
            strategy = st.selectbox("Chiến lược", sorted(STRATEGY_MODULES))
            raw_opts = st.text_input("Tuỳ chọn (JSON)", "{}")
            try:
                options = json.loads(raw_opts)
            except json.JSONDecodeError:
                st.error("Tuỳ chọn không phải JSON hợp lệ")
                options = {}
        else:
            strategy, options = MODES[mode]
        seconds = st.slider("Giới hạn thời gian (s)", 5, 110, 30)
        run = st.button("Chạy", type="primary")

    data = None
    if upload is not None:
        data = json.load(upload)
    elif sample != "(không)":
        data = json.loads((TRAIN_DIR / sample).read_text(encoding="utf-8"))

    if run and data is not None:
        problem = loadProblem(json.loads(json.dumps(data)))
        with st.spinner(f"Đang xếp ({strategy}, tối đa {seconds} s)…"):
            t0 = time.perf_counter()
            layout = getStrategy(strategy).solve(problem, t0 + seconds, **options)
            elapsed = time.perf_counter() - t0
        st.session_state["result"] = {
            "data": data,
            "solution": {"placements": _formatNumbers(layout.toPlacements())},
            "elapsed": elapsed,
            "n_max": problem.n_max,
            "strategy": strategy,
            "winner": layout.stats.get("winner"),
        }

    result = st.session_state.get("result")
    with right:
        if result is None:
            st.write("Chọn file đề và bấm **Chạy**.")
        else:
            data = result["data"]
            all_sets = sorted({p["set_id"] for p in result["solution"]["placements"]})
            drop = st.multiselect("Bỏ bớt bộ (chỉnh tay trước khi xuất)", all_sets)
            solution = {"placements": [p for p in result["solution"]["placements"] if p["set_id"] not in drop]}
            report = check(data, solution)
            c1, c2, c3, c4, c5 = st.columns(5)
            c1.metric("Số bộ n", report["n"], help=f"Cận trên n_max = {result['n_max']}")
            c2.metric("n / n_max", f"{report['n'] / max(result['n_max'], 1):.0%}")
            c3.metric("Tỉ lệ dùng vải", f"{report['utilization']:.1%}")
            c4.metric("WA (mm²)", f"{report['WA']:,.0f}")
            c5.metric("Thời gian", f"{result['elapsed']:.1f} s")
            st.caption(
                f"Chiến lược: {result['strategy']}"
                + (f" (thắng: {result['winner']})" if result["winner"] else "")
                + f" · phần vải thừa ≈ {report['WA'] / 1e6 * FABRIC_PRICE_PER_M2:,.0f} đ (ước tính)"
            )
            if report["valid"]:
                st.success("Hợp lệ theo checker nội bộ")
            else:
                st.error(f"{len(report['errors'])} lỗi checker")
                st.dataframe(pd.DataFrame(report["errors"][:200]))
            st.components.v1.html(layoutSvg(data, solution), height=360, scrolling=True)
            d1, d2 = st.columns(2)
            d1.download_button(
                "Tải JSON nộp", json.dumps(solution), "output.json", "application/json", disabled=not report["valid"]
            )
            d2.download_button("Tải DXF cho xưởng", layoutDxf(data, solution), "layout.dxf", "application/dxf")

with tab_bench:
    if RESULTS_CSV.exists():
        df = pd.read_csv(RESULTS_CSV)
        df["config"] = df["strategy"] + " s" + df["strategy_version"].astype(str).str.zfill(3) + " · " + df["tag"].fillna("")
        st.dataframe(
            df[
                [
                    "config",
                    "engine_version",
                    "files",
                    "invalid",
                    "n_mean",
                    "ratio_mean",
                    "time_mean",
                    "time_max",
                    "over_time_limit",
                    "csv",
                ]
            ]
        )
        st.bar_chart(df.set_index("config")["n_mean"])
    else:
        st.write("Chưa có results/bench_results.csv")
