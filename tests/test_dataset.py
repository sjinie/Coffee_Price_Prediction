"""연구용 데이터셋(coffee.dataset.build)과 후보 피처(features.candidate_features, features._price_features)의 계약 테스트.

아직 없는 것(coffee.dataset, _price_features, candidate_features, 설정의 candidates)은 테스트 함수 안에서
가져온다. 그래야 운영 경로(build_dataset)의 회귀 테스트가 이 파일에서 따로 돌아간다.
"""
import numpy as np
import pandas as pd

from conftest import make_sources
from coffee.config import HORIZONS
from coffee.features import ALL_FEATURES, EXTRA_FEATURES, build_dataset, price_features, trading_sessions

# 이 Run 전의 코드(커밋 25eca82)로 build_dataset(make_sources())를 계산한 값: 열 → (값이 있는 행 수, 합)
BUILD_DATASET_SUMS = {
    "close": (632, 58434.0416840309),
    "ret_1": (631, -0.374128635924923),
    "ret_5": (627, -1.82728831945181),
    "ret_20": (612, -6.08753422892554),
    "ret_60": (572, -13.3915840074478),
    "vol_5": (627, 11.8858087635678),
    "log_vol_5": (627, -2530.34840342273),
    "vol_20": (612, 12.1783907743307),
    "log_vol_20": (612, -2404.08861103884),
    "vol_60": (572, 11.4950647428537),
    "log_vol_60": (572, -2236.77734382295),
    "ma_gap_60": (573, -9.54483316946895),
    "vol_ratio_5_60": (572, 547.292368956539),
    "vol_ratio_20_60": (572, 571.637222429285),
    "brl_chg_20": (610, -0.426234779414623),
    "cop_chg_20": (611, -6.02870190791551),
    "rate_chg_20": (610, -7.10034363818731),
    "oil_chg_20": (610, 8.28360037859461),
    "freight_chg_60": (572, -4.06479085435719),
    "brl_chg_60": (570, -1.87587048104363),
    "brl_chg_120": (510, -5.40386532820724),
    "cop_chg_60": (571, -18.0844786199638),
    "rate_chg_60": (570, -22.481377875667),
    "oil_chg_60": (570, 23.623975438921),
    "freight_chg_120": (512, -8.56452617814934),
    "br_sul_minas_rain_anom": (632, 3396.22546599367),
    "br_sul_minas_spi90": (632, 438.347335293423),
    "br_sul_minas_temp_anom": (632, 81.1322044463449),
    "br_sul_minas_heat_anom": (632, 408.667046188887),
    "br_sul_minas_cold_anom": (632, 91.4308716300462),
    "br_cerrado_rain_anom": (632, 526.643376992676),
    "br_cerrado_spi90": (632, 63.4085330897974),
    "br_cerrado_temp_anom": (632, 38.0895886547591),
    "br_cerrado_heat_anom": (632, -525.648286191006),
    "br_cerrado_cold_anom": (632, -59.0853915012698),
    "br_alta_mogiana_rain_anom": (632, -378.379810168026),
    "br_alta_mogiana_spi90": (632, 51.8004505102271),
    "br_alta_mogiana_temp_anom": (632, 34.1141604685774),
    "br_alta_mogiana_heat_anom": (632, 47.1289067217545),
    "br_alta_mogiana_cold_anom": (632, 57.4847925091509),
    "co_huila_rain_anom": (632, -753.076577242572),
    "co_huila_spi90": (632, -46.3262947956757),
    "co_huila_temp_anom": (632, -30.2241030089703),
    "co_huila_heat_anom": (632, -424.320315959532),
    "co_caldas_rain_anom": (632, -1202.89518991728),
    "co_caldas_spi90": (632, -139.534937161732),
    "co_caldas_temp_anom": (632, -23.5689254530413),
    "co_caldas_heat_anom": (632, -382.072494835531),
    "co_antioquia_rain_anom": (632, -542.74592916719),
    "co_antioquia_spi90": (632, 1.13493216773823),
    "co_antioquia_temp_anom": (632, 9.09247989170827),
    "co_antioquia_heat_anom": (632, 283.645203665448),
    "enso": (632, 6.12460623638435),
    "enso_chg_3m": (569, 100.004329293278),
    "br_rain90_z": (632, 184.149210654171),
    "br_temp30_z": (632, 143.124368450249),
    "br_heat30_z": (632, 5.10461937207825),
    "br_tmin7_z": (632, -528.173532952445),
    "co_rain90_z": (632, -60.6979021647131),
    "co_temp30_z": (632, -47.0160083835465),
    "br_drought_days90": (632, 0),
    "co_wet_days90": (632, 0),
    "br_cold_days30": (632, 2063),
    "br_tmin7_z_frost": (632, -180.550460820551),
    "br_rain30_z_flowering": (632, 59.9165839388532),
    "enso_state": (632, 41),
    "month_sin": (632, -84.3012701892219),
    "month_cos": (632, 14.8038475772933),
    "biennial_sin": (632, 69.1482118249319),
    "biennial_cos": (632, 92.5192210662663),
    "y_5": (627, -1.82728831945181),
    "v_5": (627, -2530.34840342273),
    "y_20": (612, -6.08753422892554),
    "v_20": (612, -2404.08861103884),
    "y_60": (572, -13.3915840074478),
    "v_60": (572, -2236.77734382295),
}


def test_build_dataset_output_is_unchanged_by_this_run():
    """완료 기준 13: 운영 경로 build_dataset의 출력이 이 Run 전과 같다(열 이름·순서, 열마다 값 수와 합, 한 행의 값)."""
    data = build_dataset(make_sources())
    assert len(data) == 632
    assert list(data.select_dtypes("number").columns) == list(BUILD_DATASET_SUMS)
    for column, (count, total) in BUILD_DATASET_SUMS.items():
        assert data[column].notna().sum() == count, column
        assert np.isclose(data[column].sum(), total, rtol=1e-9, atol=1e-9), column
    row = data.loc["2016-06-30"]
    assert np.isclose(row["close"], 77.28357550640101, rtol=1e-12)
    assert np.isclose(row["ret_20"], -0.053886029148646486, rtol=1e-9)
    assert np.isclose(row["vol_60"], 0.021200339985163682, rtol=1e-9)
    assert np.isclose(row["brl_chg_20"], 0.0019798601866476417, rtol=1e-9)
    assert np.isclose(row["br_rain90_z"], -0.41547044944969286, rtol=1e-9)
    assert np.isclose(row["y_20"], 0.030829283054584683, rtol=1e-9)
