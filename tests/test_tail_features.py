import numpy as np
import pandas as pd

from coffee.features import TAIL_FEATURES, tail_features

NAN = np.nan


def make_frame(n: int, **columns) -> pd.DataFrame:
    """tail_features가 읽는 열을 가진 작은 표. 주지 않은 열은 아무 일도 없는 값으로 채운다."""
    base = {"ret": 0.0, "log_price": 0.0, "sigma": 0.5, "cot_net_oi": 0.0, "br_tmin7_z_frost": 0.0, "br_rain90_z": 0.0}
    base.update(columns)
    index = pd.bdate_range("2010-01-04", periods=n)
    return pd.DataFrame({name: np.broadcast_to(np.asarray(value, float), n) for name, value in base.items()}, index=index)


def test_output_has_tail_feature_columns_and_same_index():
    frame = make_frame(30)
    out = tail_features(frame)
    assert list(out.columns) == TAIL_FEATURES
    assert out.index.equals(frame.index)


def test_big_move_counts_moves_beyond_two_previous_sigma():
    ret = np.zeros(45)
    ret[21] = 1.0     # 정확히 2·sigma(0.5): 큰 움직임이 아니다
    ret[22] = -1.01   # 2·sigma 초과
    ret[23] = NAN     # 수익률 결측은 0
    ret[24] = 1.5
    out = tail_features(make_frame(45, ret=ret))["big_move_n20"]
    # 0행은 sigma_{-1}이 없어 big이 결측이고, 0행을 품은 창(0~19행)은 결측이다
    assert out.iloc[:20].isna().all()
    expected = np.zeros(25)      # 20~44행
    expected[2:4] = 1            # 22행(큰 움직임), 23행(수익률 결측은 0)
    expected[4:22] = 2           # 24~41행: 22, 24행이 창 안
    expected[22:24] = 1          # 42, 43행: 22행이 창 밖
    np.testing.assert_array_equal(out.iloc[20:].to_numpy(), expected)


def test_big_move_is_missing_while_previous_sigma_missing_in_window():
    sigma = np.full(50, 0.5)
    sigma[30] = NAN  # 31행의 big이 결측 → 31~50행 창이 결측
    out = tail_features(make_frame(50, sigma=sigma))["big_move_n20"]
    assert out.iloc[20:31].eq(0).all()
    assert out.iloc[31:].isna().all()


def test_drawdown_is_gap_to_max_of_last_250_rows():
    log_price = np.zeros(260)
    log_price[5] = 1.0
    log_price[255] = 0.5
    out = tail_features(make_frame(260, log_price=log_price))["drawdown_250"]
    assert out.iloc[:249].isna().all()          # 창이 다 차지 않았다
    assert out.iloc[249] == -1.0                # 0~249행, 고점 1.0
    assert out.iloc[254] == -1.0                # 5~254행: 고점이 정확히 창의 첫 행
    assert out.iloc[255] == 0.0                 # 6~255행: 1.0이 빠지고 자기 자신이 고점
    assert out.iloc[256] == -0.5
    assert (out.dropna() <= 0).all()


def test_drawdown_is_missing_when_window_has_missing_price():
    log_price = np.zeros(560)
    log_price[300] = NAN
    out = tail_features(make_frame(560, log_price=log_price))["drawdown_250"]
    assert out.iloc[299] == 0.0
    assert out.iloc[300:550].isna().all()       # 300~549행 창에 300행이 있다
    assert out.iloc[550] == 0.0


def test_cot_percentile_needs_504_previous_values_and_excludes_today():
    cot = np.arange(760, dtype=float)
    out = tail_features(make_frame(760, cot_net_oi=cot))["cot_net_pct_3y"]
    assert out.iloc[:504].isna().all()          # 직전 값이 503개 이하
    assert out.iloc[504] == 1.0                 # 직전 504개가 모두 작다


def test_cot_percentile_uses_only_previous_756_rows_and_strictly_smaller():
    cot = np.arange(758, dtype=float)
    cot[0] = -1.0     # 757행에서는 창(1~756행) 밖
    cot[757] = 0.5
    out = tail_features(make_frame(758, cot_net_oi=cot))["cot_net_pct_3y"]
    assert out.iloc[757] == 0.0                 # 1~756 중 0.5보다 작은 값이 없다

    cot[757] = 379.0  # 같은 값 379는 세지 않는다: 1~378 → 378/756
    out = tail_features(make_frame(758, cot_net_oi=cot))["cot_net_pct_3y"]
    assert out.iloc[757] == 0.5


def test_cot_percentile_missing_rules():
    cot = np.arange(760, dtype=float)
    cot[:253] = NAN   # 756행의 창(0~755행)에는 503개, 757행(1~756행)에는 504개
    cot[758] = NAN
    out = tail_features(make_frame(760, cot_net_oi=cot))["cot_net_pct_3y"]
    assert np.isnan(out.iloc[756])
    assert out.iloc[757] == 1.0
    assert np.isnan(out.iloc[758])              # 오늘 값이 결측
    assert out.iloc[759] == 1.0


def test_cold_excess_sums_shortfall_below_minus_two_over_21_rows():
    z = np.zeros(60)
    z[25] = -2.0      # 정확히 −2: 초과분 0
    z[26] = -3.0      # 1
    z[27] = -2.5      # 0.5
    out = tail_features(make_frame(60, br_tmin7_z_frost=z))["br_cold_excess_21"]
    assert out.iloc[:20].isna().all()
    assert out.iloc[25] == 0.0
    assert out.iloc[26] == 1.0
    assert out.iloc[27] == 1.5
    assert out.iloc[46] == 1.5                  # 26~46행
    assert out.iloc[47] == 0.5
    assert out.iloc[48] == 0.0


def test_cold_excess_is_missing_when_window_has_missing():
    z = np.zeros(60)
    z[30] = NAN
    out = tail_features(make_frame(60, br_tmin7_z_frost=z))["br_cold_excess_21"]
    assert out.iloc[29] == 0.0
    assert out.iloc[30:51].isna().all()
    assert out.iloc[51] == 0.0


def test_drought_excess_sums_shortfall_below_minus_one_and_half_over_63_rows():
    z = np.zeros(140)
    z[70] = -1.5      # 정확히 −1.5: 초과분 0
    z[71] = -2.5      # 1
    z[100] = NAN
    out = tail_features(make_frame(140, br_rain90_z=z))["br_drought_excess_63"]
    assert out.iloc[:62].isna().all()
    assert out.iloc[62] == 0.0
    assert out.iloc[70] == 0.0
    assert out.iloc[71] == 1.0
    assert out.iloc[99] == 1.0
    assert out.iloc[100:163].isna().all()


def _since_case(name: str, column: str, threshold: float):
    z = np.zeros(260)
    z[:2] = NAN       # 첫 유효값 앞은 결측
    z[3] = threshold  # 기준값과 같으면 켜진다
    z[5] = NAN        # 첫 유효값 뒤의 결측은 꺼진 날로 센다
    out = tail_features(make_frame(260, **{column: z}))[name]
    assert out.iloc[:2].isna().all()
    assert out.iloc[2] == 250                   # 아직 켜진 날이 없다
    assert out.iloc[3] == 0
    assert out.iloc[4] == 1
    assert out.iloc[5] == 2
    assert out.iloc[6] == 3
    assert out.iloc[252] == 249
    assert out.iloc[253] == 250                 # 250에서 자른다
    assert out.iloc[259] == 250


def test_cold_since_counts_rows_from_last_cold_day_capped_at_250():
    _since_case("br_cold_since", "br_tmin7_z_frost", -2.0)


def test_drought_since_counts_rows_from_last_dry_day_capped_at_250():
    _since_case("br_drought_since", "br_rain90_z", -1.5)


def test_since_ignores_values_just_above_threshold():
    z = np.zeros(10)
    z[3] = -1.99
    out = tail_features(make_frame(10, br_tmin7_z_frost=z, br_rain90_z=z))
    assert out["br_cold_since"].eq(250).all()
    z[3] = -1.49
    out = tail_features(make_frame(10, br_rain90_z=z))
    assert out["br_drought_since"].eq(250).all()


def test_later_rows_never_change_earlier_values():
    """뒤 행의 입력을 모두 바꿔도 앞 행의 값은 그대로여야 한다."""
    rng = np.random.default_rng(0)
    n, cut = 1100, 900
    columns = {
        "ret": rng.normal(0, 0.02, n), "log_price": np.cumsum(rng.normal(0, 0.02, n)),
        "sigma": rng.uniform(0.01, 0.03, n), "cot_net_oi": rng.normal(0, 1, n),
        "br_tmin7_z_frost": rng.normal(-1, 1.5, n), "br_rain90_z": rng.normal(-0.5, 1, n),
    }
    for values in columns.values():
        values[rng.choice(200, 20, replace=False)] = NAN  # 결측은 앞쪽에만: 250행 창이 뒤에서 다 찬다
    before = tail_features(make_frame(n, **columns))
    changed = {name: values.copy() for name, values in columns.items()}
    for values in changed.values():
        values[cut:] = values[cut:] * -3 + 5
        values[cut + 7] = NAN
    after = tail_features(make_frame(n, **changed))
    pd.testing.assert_frame_equal(before.iloc[:cut], after.iloc[:cut])
    assert before.iloc[:cut].notna().any().all()   # 비교가 결측끼리만의 비교가 아니다
