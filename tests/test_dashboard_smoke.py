"""Automated smoke, filter-logic, and k>=20 verification for the aggregate-only Streamlit dashboard."""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from streamlit.testing.v1 import AppTest

from dashboard.components.data_loader import HOUR_BAND_ORDER, load_dashboard_data
from dashboard.components.filters import (
    FilterState,
    filter_aggregate_orders,
    filter_hourly_window_cube,
    filter_store_night_city_daily,
    filter_store_weekly,
)


def test_aggregate_filter_logic() -> None:
    data = load_dashboard_data()
    all_bands = tuple(HOUR_BAND_ORDER)

    # 1. Default post-launch full slice (daily cube)
    fs_sl = FilterState(
        cities=("Bengaluru", "Gurugram", "Hyderabad", "Mumbai"),
        date_start=date(2026, 9, 28),
        date_end=date(2026, 11, 22),
        hour_bands=all_bands,
        weeks=(9, 10, 11, 12, 13, 14, 15, 16),
        experiment_groups=("control", "free_delivery"),
        periods=("night", "day"),
        scope_label="Since Launch",
    )
    o, grain = filter_aggregate_orders(data, fs_sl)
    cal = filter_store_night_city_daily(data, fs_sl)
    assert grain == "daily"
    assert int(o["orders"].sum()) == 173_726, f"Expected 173726, got {o['orders'].sum()}"
    wcpe = data["agg_sum_wcpe"]
    assert int(wcpe.loc[wcpe["is_since_launch"], "refund_count"].sum()) == 5_677
    assert int(cal["night_enabled_stores"].sum()) == 896
    assert abs(float(cal["night_store_cost_inr"].sum()) - 2_060_800.0) < 1e-6

    # 2. Single city + night only + single hour band (daily_hb cube)
    fs_hyd_n = FilterState(
        cities=("Hyderabad",),
        date_start=date(2026, 9, 28),
        date_end=date(2026, 11, 22),
        hour_bands=("00-04 Night",),
        weeks=(9, 10, 11, 12, 13, 14, 15, 16),
        experiment_groups=("control", "free_delivery"),
        periods=("night",),
        scope_label="Hyd Night",
    )
    o_hn, g_hn = filter_aggregate_orders(data, fs_hyd_n)
    c_hn = filter_store_night_city_daily(data, fs_hyd_n)
    assert g_hn == "daily_hb"
    assert int(o_hn["orders"].sum()) == 5_061
    assert int(c_hn["night_enabled_stores"].sum()) == 224

    # 3. Single hour band + single experiment arm -> privacy weekly rollup (k >= 131)
    fs_priv = FilterState(
        cities=("Bengaluru", "Gurugram", "Hyderabad", "Mumbai"),
        date_start=date(2026, 9, 28),
        date_end=date(2026, 10, 4),
        hour_bands=("00-04 Night",),
        weeks=(9,),
        experiment_groups=("free_delivery",),
        periods=("night",),
        scope_label="Wk9 Treat Night",
    )
    o_p, g_p = filter_aggregate_orders(data, fs_priv)
    assert g_p == "weekly_privacy_rollup"
    assert int(o_p["orders"].min()) >= 20
    assert int(o_p["orders"].sum()) > 0

    # 4. Day only -> zero night store costs
    fs_day = FilterState(
        cities=("Bengaluru", "Gurugram", "Hyderabad", "Mumbai"),
        date_start=date(2026, 9, 28),
        date_end=date(2026, 11, 22),
        hour_bands=("06-10 Morning", "10-16 Midday", "16-22 Evening", "22-24 Late Evening"),
        weeks=(9, 10, 11, 12, 13, 14, 15, 16),
        experiment_groups=("control", "free_delivery"),
        periods=("day",),
        scope_label="Day Only",
    )
    o_d, _ = filter_aggregate_orders(data, fs_day)
    c_d = filter_store_night_city_daily(data, fs_day)
    assert int(o_d["orders"].sum()) == 144_383
    assert len(c_d) == 0

    # 5. Hourly cube & store weekly cube parity
    h_sl, h_note = filter_hourly_window_cube(data, fs_sl)
    assert h_note == "Since Launch (Wks 9–16)"
    assert int(h_sl["orders"].sum()) == 173_726
    assert int(h_sl["orders"].min()) >= 20

    sw_sl = filter_store_weekly(data, fs_sl)
    assert int(sw_sl["orders"].sum()) == 173_726
    assert int(sw_sl["orders"].min()) >= 20

    # 6. Empty city filter -> graceful empty DF
    fs_empty = FilterState(
        cities=(),
        date_start=date(2026, 9, 28),
        date_end=date(2026, 11, 22),
        hour_bands=all_bands,
        weeks=(9,),
        experiment_groups=("control",),
        periods=("night",),
        scope_label="Empty",
    )
    assert filter_aggregate_orders(data, fs_empty)[0].empty
    print("PASS: All 6 aggregate FilterState & privacy-rollup tests passed!")


def test_all_pages_render_via_apptest() -> None:
    app_path = str(ROOT / "dashboard" / "app.py")
    pages = [
        "1. Executive Overview",
        "2. Business Performance",
        "3. Unit Economics",
        "4. Experiment Analysis",
        "5. Customer Analysis",
        "6. Data Quality",
        "7. Answer Table",
        "8. Demand Forecast",
        "9. Ask the Data",
    ]
    for page in pages:
        at = AppTest.from_file(app_path, default_timeout=30)
        at.run()
        assert not at.exception, f"Initial load exception: {at.exception}"
        at.sidebar.radio[0].set_value(page).run()
        assert not at.exception, f"Exception on page '{page}': {at.exception}"
        assert len(at.error) == 0, f"st.error on page '{page}': {[e.value for e in at.error]}"
        print(f"PASS: Page rendered cleanly -> {page}")

    # Test interactive sidebar filter combinations
    at = AppTest.from_file(app_path, default_timeout=30)
    at.run()
    at.sidebar.radio[1].set_value("All 16 Weeks").run()
    assert not at.exception
    at.sidebar.multiselect[0].set_value(["Hyderabad"]).run()
    assert not at.exception
    at.sidebar.radio[2].set_value("Night Only (00–04 IST)").run()
    assert not at.exception
    # Test single hour band + single arm (triggers weekly privacy rollup!)
    at.sidebar.multiselect[1].set_value(["00-04 Night"]).run()
    at.sidebar.multiselect[3].set_value(["free_delivery"]).run()
    assert not at.exception
    at.sidebar.radio[0].set_value("3. Unit Economics").run()
    assert not at.exception
    at.sidebar.radio[0].set_value("5. Customer Analysis").run()
    assert not at.exception
    at.sidebar.multiselect[0].set_value([]).run()
    assert not at.exception
    assert len(at.warning) >= 1, "Expected graceful warning on empty city selection!"
    print("PASS: All interactive filter combinations, privacy rollups & empty states passed!")


if __name__ == "__main__":
    test_aggregate_filter_logic()
    test_all_pages_render_via_apptest()
    print("=" * 60)
    print("ALL AGGREGATE-ONLY DASHBOARD TESTS PASSED!")
    print("=" * 60)
