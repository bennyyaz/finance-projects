"""Project 1 checks from the guide. Run from the repo root: pytest tests -q"""
import os
import sys

import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "01_research_terminal"))
import valuation as V
import terminal as T
import snapshot as S


def test_dcf_matches_hand_calc():
    d = V.dcf(100, [0.0, 0.0], 0.10, 0.02, 0, 1)  # flat FCF of 100 for 2 years
    tv = 100 * 1.02 / (0.10 - 0.02)
    expected = 100 / 1.1 + 100 / 1.1 ** 2 + tv / 1.1 ** 2
    assert d["enterprise_value"] == pytest.approx(expected)


def test_dcf_rejects_wacc_below_growth():
    with pytest.raises(ValueError):
        V.dcf(100, [0.05], 0.03, 0.04, 0, 1)


def test_value_falls_when_wacc_rises():
    s = V.sensitivity(100, [.05] * 5, 0, 10, [.08, .09, .10], [.02, .025, .03])
    assert (s.diff().dropna().values < 0).all()
    assert (s.diff(axis=1).dropna(axis=1).values > 0).all()


def test_net_debt_reduces_equity():
    a = V.dcf(100, [.05] * 3, .09, .02, 0, 10)
    b = V.dcf(100, [.05] * 3, .09, .02, 500, 10)
    assert a["equity_value"] - b["equity_value"] == pytest.approx(500)


def test_wacc_between_costs():
    w = V.wacc(800, 200, 0.10, 0.06, 0.25)
    assert 0.045 < w < 0.10


def test_comps_median_ignores_outlier():
    peers = pd.DataFrame({"price": [10] * 4, "shares": [1] * 4, "debt": [0] * 4, "cash": [0] * 4,
                          "ebitda": [1, 1, 1, 0.01], "net_income": [1] * 4, "revenue": [5] * 4},
                         index=list("ABCD"))
    t = V.comps_table(peers)
    assert t["EV/EBITDA"].median() == pytest.approx(10)


def test_offline_run_matches_guide(monkeypatch):
    """The guide's printed SynthCo results: DCF 86.12, WACC 9.01%, TV share 74% (at the guide's RF/ERP)."""
    monkeypatch.setattr(T, "RF", 0.043)
    monkeypatch.setattr(T, "ERP", 0.050)
    monkeypatch.setattr(T, "COST_DEBT", 0.055)
    a = T.analyse(T.synthetic_company(), T.synthetic_peers(), growth_path=(0.08, 0.07, 0.06, 0.05, 0.04))
    assert a["dcf"]["value_per_share"] == pytest.approx(86.12, abs=0.01)
    assert a["wacc"] == pytest.approx(0.0901, abs=0.0001)
    assert round(a["dcf"]["tv_share_of_ev"], 2) == 0.74


def test_reverse_dcf_round_trip():
    """Value a company at 3% growth, then ask what growth justifies that value: must return 3%."""
    price = V.dcf(100, [0.03] * 5, 0.09, 0.02, 200, 10)["value_per_share"]
    assert V.reverse_dcf(100, 0.09, 0.02, 200, 10, price) == pytest.approx(0.03, abs=1e-6)


def test_reverse_dcf_negative_growth():
    price = V.dcf(100, [-0.04] * 5, 0.09, 0.02, 0, 10)["value_per_share"]
    assert V.reverse_dcf(100, 0.09, 0.02, 0, 10, price) == pytest.approx(-0.04, abs=1e-6)


def test_reverse_dcf_impossible_price_errors():
    with pytest.raises(ValueError):
        V.reverse_dcf(100, 0.09, 0.02, 0, 10, price=1e9)


def test_scenarios_ordered():
    s = V.scenario_values(100, T.SCENARIOS, 0.09, 0.02, 0, 10)["Value per share"].astype(float)
    assert s["Bear"] < s["Base"] < s["Bull"]


def test_scenario_uses_its_own_terminal_growth():
    specs = {"Plain": [0.02] * 5, "Own g": {"path": [0.02] * 5, "g": 0.0}}
    s = V.scenario_values(100, specs, 0.09, 0.025, 0, 10)
    assert float(s.loc["Plain", "Value per share"]) == pytest.approx(V.dcf(100, [0.02] * 5, 0.09, 0.025, 0, 10)["value_per_share"])
    assert float(s.loc["Own g", "Value per share"]) == pytest.approx(V.dcf(100, [0.02] * 5, 0.09, 0.0, 0, 10)["value_per_share"])
    assert float(s.loc["Own g", "Terminal growth"]) == 0.0


def test_verified_inputs_override_yfinance(tmp_path):
    import json
    (tmp_path / "SYN.json").write_text(json.dumps({"_note": "x", "as_of": "2026-09-30", "debt": 5e9, "cash": 1e9}))
    c = T.apply_verified_inputs(T.synthetic_company(), "syn", folder=str(tmp_path))
    assert c["debt"] == 5e9 and c["cash"] == 1e9 and c["fcf0"] == 2.4e9  # untouched keys keep yfinance values
    assert c["inputs_as_of"] == "2026-09-30" and "_note" not in c


def test_value_curve_matches_dcf_and_rises_with_growth():
    curve = V.value_curve(1000, 0.09, 0.025, 500, 100, [-0.05, 0.0, 0.05])
    assert curve[0.0] == pytest.approx(V.dcf(1000, [0.0] * 5, 0.09, 0.025, 500, 100)["value_per_share"])
    assert curve.is_monotonic_increasing


def test_monte_carlo_with_no_uncertainty_equals_dcf():
    mc = V.monte_carlo(1000, 500, 100, 0.09, 0.0, 0.02, 0.0, 0.025, 0.0, n=50)
    expected = V.dcf(1000, [0.02] * 5, 0.09, 0.025, 500, 100)["value_per_share"]
    assert mc["values"] == pytest.approx([expected] * 50)


def test_monte_carlo_is_repeatable_and_keeps_terminal_growth_below_wacc():
    a = V.monte_carlo(1000, 500, 100, 0.09, 0.02, 0.02, 0.05, 0.025, 0.02, n=5000, seed=1)
    b = V.monte_carlo(1000, 500, 100, 0.09, 0.02, 0.02, 0.05, 0.025, 0.02, n=5000, seed=1)
    assert (a["values"] == b["values"]).all()
    assert (a["wacc"] - a["g"] >= 0.01 - 1e-12).all()
    assert (a["values"] > -1e9).all() and (a["values"] < 1e9).all()


def test_sbc_as_cash_cost_lowers_value():
    c = T.synthetic_company()
    base = T.analyse(c, T.synthetic_peers())["dcf"]["value_per_share"]
    c_sbc = dict(c, fcf0=c["fcf0"] - 0.3e9)
    assert T.analyse(c_sbc, T.synthetic_peers())["dcf"]["value_per_share"] < base


def test_snapshot_keeps_optional_sbc(tmp_path):
    c = dict(T.synthetic_company(), sbc=0.3e9)
    S.save_snapshot(S.build_snapshot("SYN", c, T.synthetic_peers()), c["hist"], folder=str(tmp_path))
    c2, _, _ = S.load_snapshot("SYN", folder=str(tmp_path))
    assert c2["sbc"] == 0.3e9


def test_snapshot_round_trip_gives_same_valuation(tmp_path):
    c, peers = T.synthetic_company(), T.synthetic_peers()
    snap = S.build_snapshot("SYN", c, peers)
    S.save_snapshot(snap, c["hist"], folder=str(tmp_path))
    assert S.list_snapshots(str(tmp_path)) == ["SYN"]
    c2, peers2, snap2 = S.load_snapshot("SYN", folder=str(tmp_path))
    a1, a2 = T.analyse(c, peers), T.analyse(c2, peers2)
    assert a2["dcf"]["value_per_share"] == pytest.approx(a1["dcf"]["value_per_share"])
    assert a2["implied"].values == pytest.approx(a1["implied"].values)
    assert len(c2["hist"]) == len(c["hist"])
    assert snap2["scenarios"]["Bear"]["g"] == T.SCENARIOS["Bear"]["g"]


def test_snapshot_refuses_missing_inputs():
    c = T.synthetic_company()
    c["fcf0"] = float("nan")
    with pytest.raises(ValueError):
        S.build_snapshot("SYN", c, T.synthetic_peers())


def test_explicit_assumptions_do_not_change_globals():
    before = (T.RF, T.ERP, T.G_TERM)
    a = T.analyse(T.synthetic_company(), T.synthetic_peers(), rf=0.03, erp=0.06, g_term=0.01)
    assert (T.RF, T.ERP, T.G_TERM) == before
    assert a["assumptions"]["rf"] == 0.03 and a["assumptions"]["g_term"] == 0.01


def test_analyse_has_scenarios_and_implied_growth():
    a = T.analyse(T.synthetic_company(), T.synthetic_peers())
    assert list(a["scenarios"].index) == ["Bear", "Base", "Bull"]
    assert a["dcf"]["value_per_share"] == pytest.approx(float(a["scenarios"].loc["Base", "Value per share"]))
    assert -0.5 < a["implied_growth"] < 0.5
