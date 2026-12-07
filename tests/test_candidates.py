from datetime import date, datetime, timedelta, timezone

import numpy as np
import pandas as pd
import pytest
import requests

from coffee import sources

COT_CSV = (
    '"report_date_as_yyyy_mm_dd","noncomm_positions_long_all","noncomm_positions_short_all",'
    '"comm_positions_long_all","comm_positions_short_all","open_interest_all"\n'
    '"2019-03-19T00:00:00.000","69517","124651","167587","126780","331973"\n'
    '"2019-03-26T00:00:00.000","71443","128165","172066","129413","345887"\n'
)

COT_COLUMNS = {"date", "noncomm_long", "noncomm_short", "comm_long", "comm_short", "open_interest"}
COT_VALUE_COLUMNS = ["noncomm_long", "noncomm_short", "comm_long", "comm_short", "open_interest"]


class FakeResponse:
    def __init__(self, text=""):
        self.text = text


def test_fetch_cot_parses_contract_columns_and_values(monkeypatch):
    """CFTC COT CSV 응답을 계약된 열 이름과 숫자 값(미결제약정 포함)으로 파싱한다."""
    monkeypatch.setattr(sources, "_get", lambda *args, **kwargs: FakeResponse(text=COT_CSV))

    frame = sources.fetch_cot(date(2019, 3, 1), date(2019, 3, 31))

    assert set(frame.columns) == COT_COLUMNS
    assert len(frame) == 2
    assert pd.api.types.is_datetime64_any_dtype(frame["date"])
    for column in COT_VALUE_COLUMNS:
        assert pd.api.types.is_numeric_dtype(frame[column])

    indexed = frame.set_index("date")
    first = indexed.loc[pd.Timestamp("2019-03-19")]
    assert first["noncomm_long"] == 69517
    assert first["noncomm_short"] == 124651
    assert first["comm_long"] == 167587
    assert first["comm_short"] == 126780
    assert first["open_interest"] == 331973

    second = indexed.loc[pd.Timestamp("2019-03-26")]
    assert second["noncomm_long"] == 71443
    assert second["open_interest"] == 345887


@pytest.mark.parametrize("bad_csv", [
    # 미결제약정 열이 빠진 응답
    (
        '"report_date_as_yyyy_mm_dd","noncomm_positions_long_all","noncomm_positions_short_all",'
        '"comm_positions_long_all","comm_positions_short_all"\n'
        '"2019-03-19T00:00:00.000","69517","124651","167587","126780"\n'
    ),
    # 집계일 열이 빠진 응답
    (
        '"noncomm_positions_long_all","noncomm_positions_short_all",'
        '"comm_positions_long_all","comm_positions_short_all","open_interest_all"\n'
        '"69517","124651","167587","126780","331973"\n'
    ),
    # 포지션 값이 숫자가 아닌 응답
    (
        '"report_date_as_yyyy_mm_dd","noncomm_positions_long_all","noncomm_positions_short_all",'
        '"comm_positions_long_all","comm_positions_short_all","open_interest_all"\n'
        '"2019-03-19T00:00:00.000","not-a-number","124651","167587","126780","331973"\n'
    ),
    # 미결제약정이 숫자가 아닌 응답
    (
        '"report_date_as_yyyy_mm_dd","noncomm_positions_long_all","noncomm_positions_short_all",'
        '"comm_positions_long_all","comm_positions_short_all","open_interest_all"\n'
        '"2019-03-19T00:00:00.000","69517","124651","167587","126780","bad"\n'
    ),
    # 필요한 숫자 열의 셀이 비어 있는 응답 (이미 저장된 날짜 행을 덮어쓰면 안 된다)
    (
        '"report_date_as_yyyy_mm_dd","noncomm_positions_long_all","noncomm_positions_short_all",'
        '"comm_positions_long_all","comm_positions_short_all","open_interest_all"\n'
        '"2019-03-12T00:00:00.000",,"124651","167587","126780","331973"\n'
    ),
    # 집계일 셀이 비어 있는 응답
    (
        '"report_date_as_yyyy_mm_dd","noncomm_positions_long_all","noncomm_positions_short_all",'
        '"comm_positions_long_all","comm_positions_short_all","open_interest_all"\n'
        '"","69517","124651","167587","126780","331973"\n'
    ),
    # 응답 본문이 비어 있는 경우
    "",
    # 응답 본문이 공백만 있는 경우
    "   \n",
    # 정상 행과 집계일이 날짜로 바뀌지 않는 행(문자열 NaT)이 함께 있는 응답
    (
        '"report_date_as_yyyy_mm_dd","noncomm_positions_long_all","noncomm_positions_short_all",'
        '"comm_positions_long_all","comm_positions_short_all","open_interest_all"\n'
        '"2019-03-19T00:00:00.000","69517","124651","167587","126780","331973"\n'
        '"NaT","69517","124651","167587","126780","331973"\n'
    ),
], ids=[
    "missing_open_interest",
    "missing_date",
    "non_numeric_position",
    "non_numeric_open_interest",
    "empty_numeric_cell",
    "empty_date_cell",
    "empty_body",
    "whitespace_body",
    "nat_date",
])
def test_fetch_cot_rejects_malformed_csv_and_preserves_existing_file(monkeypatch, tmp_path, bad_csv):
    """필수 열·값이 비었거나 숫자가 아닌 COT 응답이면 SourceError가 나고 기존 파일은 그대로 남는다."""
    path = tmp_path / "candidate_cot.parquet"
    existing = pd.DataFrame({
        "date": pd.to_datetime(["2019-03-12"]),
        "noncomm_long": [60000.0],
        "noncomm_short": [110000.0],
        "comm_long": [160000.0],
        "comm_short": [120000.0],
        "open_interest": [320000.0],
    })
    existing.to_parquet(path, index=False)
    before_bytes = path.read_bytes()

    monkeypatch.setattr(sources, "_get", lambda *args, **kwargs: FakeResponse(text=bad_csv))

    with pytest.raises(sources.SourceError) as error:
        sources.update_parquet(path, sources.fetch_cot, date(2019, 3, 1), date(2019, 3, 31), COT_VALUE_COLUMNS)

    message = str(error.value)
    assert "https://" not in message
    assert "publicreporting.cftc.gov" not in message
    assert path.read_bytes() == before_bytes
    pd.testing.assert_frame_equal(pd.read_parquet(path), existing)


def test_fetch_cot_request_error_hides_url_params_and_api_key(monkeypatch):
    """COT 요청 실패 시 SourceError 메시지에 URL, 요청 매개변수, API 키가 남지 않는다."""
    class Forbidden:
        status_code = 403

    def fail(*args, **kwargs):
        raise requests.HTTPError(
            "https://publicreporting.cftc.gov/resource/6dca-aqww.csv"
            "?$where=cftc_contract_market_code='083731'&api_key=secret-key",
            response=Forbidden(),
        )

    monkeypatch.setattr(sources.requests, "get", fail)
    monkeypatch.setattr(sources.time, "sleep", lambda seconds: None)

    with pytest.raises(sources.SourceError) as error:
        sources.fetch_cot(date(2019, 3, 1), date(2019, 3, 31))

    message = str(error.value)
    for forbidden in ("https://", "publicreporting.cftc.gov", "6dca-aqww", "$where", "083731", "secret-key"):
        assert forbidden not in message


def test_candidate_jobs_are_separate_from_source_jobs_and_match_contract(monkeypatch):
    """후보 목록은 운영 목록과 겹치지 않고 달러·VIX·COT 수집기를 계약대로 연결한다."""
    yahoo_calls, macro_calls, cot_calls = [], [], []

    def fake_yahoo(symbol, start, end):
        yahoo_calls.append((symbol, start, end))
        return pd.DataFrame({"date": [pd.Timestamp(start)], "close": [100.0]})

    def fake_macro(series_id, assumed_lag_days, start, end):
        macro_calls.append((series_id, assumed_lag_days, start, end))
        return pd.DataFrame({"date": [pd.Timestamp(start)], "release_date": [pd.Timestamp(start)],
                             "value": [15.0], "release_assumed": [False]})

    def fake_cot(start, end):
        cot_calls.append((start, end))
        return pd.DataFrame({"date": [pd.Timestamp(start)], "noncomm_long": [1.0], "noncomm_short": [1.0],
                             "comm_long": [1.0], "comm_short": [1.0], "open_interest": [2.0]})

    monkeypatch.setattr(sources, "fetch_yahoo", fake_yahoo)
    monkeypatch.setattr(sources, "fetch_macro", fake_macro)
    monkeypatch.setattr(sources, "fetch_cot", fake_cot)

    operational_names = {name for name, *_ in sources.source_jobs()}
    candidates = list(sources.candidate_jobs())
    candidate_names = {name for name, *_ in candidates}

    assert candidate_names == {"candidate_dollar", "candidate_vix", "candidate_cot"}
    assert operational_names.isdisjoint(candidate_names)

    by_name = {}
    for name, fetch, columns, start in candidates:
        assert isinstance(name, str) and callable(fetch)
        assert len(columns) > 0 and all(isinstance(col, str) for col in columns)
        assert isinstance(start, date)
        by_name[name] = fetch

    start, end = date(2020, 1, 1), date(2020, 1, 10)
    by_name["candidate_dollar"](start, end)
    by_name["candidate_vix"](start, end)
    by_name["candidate_cot"](start, end)

    assert yahoo_calls == [("DX-Y.NYB", start, end)]
    assert macro_calls == [("VIXCLS", 1, start, end)]
    assert cot_calls == [(start, end)]


def test_update_all_and_load_sources_default_to_operational_jobs_only(monkeypatch, tmp_path):
    """jobs를 넘기지 않으면 update_all과 load_sources는 운영 목록만 다룬다."""
    candidate_called = []

    def fake_prices(start, end):
        return pd.DataFrame({"date": pd.to_datetime(["2026-12-04"]), "close": [250.0]})

    def fake_candidate(start, end):
        candidate_called.append((start, end))
        return pd.DataFrame({"date": pd.to_datetime(["2026-12-01"]), "noncomm_long": [10.0],
                             "noncomm_short": [20.0], "comm_long": [30.0], "comm_short": [40.0],
                             "open_interest": [100.0]})

    def fake_source_jobs():
        yield "prices", fake_prices, ["close"], date(2026, 12, 1)

    def fake_candidate_jobs():
        yield "candidate_cot", fake_candidate, ["open_interest"], date(2026, 12, 1)

    monkeypatch.setattr(sources, "source_jobs", fake_source_jobs)
    monkeypatch.setattr(sources, "candidate_jobs", fake_candidate_jobs)

    results = sources.update_all(date(2026, 12, 4), directory=tmp_path)
    assert [row["source"] for row in results] == ["prices"]
    assert candidate_called == []
    assert (tmp_path / "prices.parquet").exists()
    assert not (tmp_path / "candidate_cot.parquet").exists()

    # 후보 파일이 없어도 기본 load_sources는 운영 목록만 읽는다
    assert set(sources.load_sources(directory=tmp_path)) == {"prices"}

    # jobs를 명시하면 후보 목록을 갱신하고 읽을 수 있다
    cand_results = sources.update_all(date(2026, 12, 4), directory=tmp_path, jobs=fake_candidate_jobs())
    assert [row["source"] for row in cand_results] == ["candidate_cot"]
    assert len(candidate_called) == 1
    assert (tmp_path / "candidate_cot.parquet").exists()

    # 후보 파일이 폴더에 있어도 jobs 없이 부르면 운영 목록만 읽는다
    assert set(sources.load_sources(directory=tmp_path)) == {"prices"}
    assert set(sources.load_sources(directory=tmp_path, jobs=fake_candidate_jobs())) == {"candidate_cot"}


def test_latest_closed_day_flips_at_23_utc():
    """23:00 UTC 직전과 직후에 마감 날짜가 하루 바뀌며 다른 시간대도 UTC로 환산한다."""
    before_close = datetime(2026, 12, 4, 22, 59, 59, tzinfo=timezone.utc)
    at_close = datetime(2026, 12, 4, 23, 0, 0, tzinfo=timezone.utc)
    after_close = datetime(2026, 12, 4, 23, 0, 1, tzinfo=timezone.utc)

    assert sources.latest_closed_day(before_close) == date(2026, 12, 3)
    assert sources.latest_closed_day(at_close) == date(2026, 12, 4)
    assert sources.latest_closed_day(after_close) == date(2026, 12, 4)

    kst = timezone(timedelta(hours=9))
    assert sources.latest_closed_day(datetime(2026, 12, 5, 7, 59, 59, tzinfo=kst)) == date(2026, 12, 3)
    assert sources.latest_closed_day(datetime(2026, 12, 5, 8, 0, 0, tzinfo=kst)) == date(2026, 12, 4)
    assert sources.latest_closed_day(datetime(2026, 12, 6, 12, 0, 0, tzinfo=timezone.utc)) == date(2026, 12, 5)


def test_update_all_keeps_pre_run_console_output_and_failed_result_keys(tmp_path, capsys):
    """update_all의 콘솔 출력과 실패 결과 키는 일일 배치 계약대로 Run 전과 같다."""
    existing_path = tmp_path / "candidate_vix.parquet"
    existing = pd.DataFrame({
        "date": pd.to_datetime(["2026-12-01", "2026-12-02", "2026-12-03"]),
        "value": [16.5, np.nan, np.nan],
    })
    existing.to_parquet(existing_path, index=False)

    def ok_fetch(start, end):
        return pd.DataFrame({"date": pd.to_datetime(["2026-12-04"]), "close": [105.0]})

    def fail(start, end):
        raise sources.SourceError("HTTP 503")

    jobs = [
        ("candidate_dollar", ok_fetch, ["close"], date(2026, 12, 1)),
        ("candidate_vix", fail, ["value"], date(2026, 12, 1)),
        ("candidate_cot", fail, COT_VALUE_COLUMNS, date(2026, 12, 1)),
    ]
    results = {row["source"]: row for row in sources.update_all(date(2026, 12, 4), directory=tmp_path, jobs=jobs)}
    out_lines = capsys.readouterr().out.splitlines()

    assert out_lines == [
        "  candidate_dollar: ok",
        "  candidate_vix: failed",
        "  candidate_cot: failed",
    ]
    assert set(results["candidate_dollar"]) == {"source", "status", "last_date"}
    assert results["candidate_dollar"]["status"] == "ok"
    assert results["candidate_dollar"]["last_date"] == "2026-12-04"

    for name in ("candidate_vix", "candidate_cot"):
        assert set(results[name]) == {"source", "status", "error"}
        assert results[name]["status"] == "failed"

    pd.testing.assert_frame_equal(pd.read_parquet(existing_path), existing)


def test_update_all_continues_after_corrupted_parquet(monkeypatch, tmp_path, capsys):
    """운영 목록 안에 손상된 Parquet 파일이 있어도 뒤의 소스가 정상 저장된다."""
    (tmp_path / "broken.parquet").write_bytes(b"broken")

    def good_fetch(start, end):
        return pd.DataFrame({"date": pd.to_datetime(["2026-12-04"]), "value": [1.0]})

    def fake_source_jobs():
        yield "broken", good_fetch, ["value"], date(2026, 12, 1)
        yield "next", good_fetch, ["value"], date(2026, 12, 1)

    monkeypatch.setattr(sources, "source_jobs", fake_source_jobs)

    results = sources.update_all(date(2026, 12, 4), directory=tmp_path)
    out_lines = capsys.readouterr().out.splitlines()

    assert [row["source"] for row in results] == ["broken", "next"]
    assert results[0]["status"] == "failed"
    assert set(results[0]) == {"source", "status", "error"}
    assert results[1] == {"source": "next", "status": "ok", "last_date": "2026-12-04"}
    assert (tmp_path / "next.parquet").exists()
    assert out_lines == ["  broken: failed", "  next: ok"]


def _has_line(output: str, *tokens: str) -> bool:
    return any(all(token in line for token in tokens) for line in output.splitlines())


def test_main_updates_operational_and_candidate_sources_across_weekend(monkeypatch, tmp_path, capsys):
    """수집 명령은 운영·후보 소스를 차례로 받고 주말 기준 금요일 마감 거래일과 가격을 대조한다."""
    call_order, requested_ends = [], []

    def make_fetch(name, frame):
        def fetch(start, end):
            call_order.append(name)
            requested_ends.append(end)
            return frame
        return fetch

    def fake_source_jobs():
        yield "prices", make_fetch(
            "prices", pd.DataFrame({"date": pd.to_datetime(["2026-12-03", "2026-12-04"]), "close": [250.0, 255.0]})
        ), ["close"], date(2026, 12, 1)
        yield "macro_rate", make_fetch(
            "macro_rate", pd.DataFrame({"date": pd.to_datetime(["2026-12-03"]), "value": [4.5]})
        ), ["value"], date(2026, 12, 1)

    def fake_candidate_jobs():
        yield "candidate_dollar", make_fetch(
            "candidate_dollar", pd.DataFrame({"date": pd.to_datetime(["2026-12-04"]), "close": [105.0]})
        ), ["close"], date(2026, 12, 1)
        yield "candidate_cot", make_fetch(
            "candidate_cot", pd.DataFrame({
                "date": pd.to_datetime(["2026-12-01"]), "noncomm_long": [10.0], "noncomm_short": [20.0],
                "comm_long": [30.0], "comm_short": [40.0], "open_interest": [100.0],
            })
        ), COT_VALUE_COLUMNS, date(2026, 12, 1)

    monkeypatch.setattr(sources, "SOURCES_DIR", tmp_path)
    monkeypatch.setattr(sources, "source_jobs", fake_source_jobs)
    monkeypatch.setattr(sources, "candidate_jobs", fake_candidate_jobs)

    # 2026-12-06(일) 12:00 UTC → latest_closed_day는 12-05(토), 마감된 최신 거래일은 12-04(금)
    code = sources.main(now=datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc))
    out = capsys.readouterr().out

    assert code == 0
    assert call_order == ["prices", "macro_rate", "candidate_dollar", "candidate_cot"]
    assert set(requested_ends) == {date(2026, 12, 5)}
    assert _has_line(out, "prices", "ok", "2026-12-04")
    assert _has_line(out, "macro_rate", "ok", "2026-12-03")
    assert _has_line(out, "candidate_dollar", "ok", "2026-12-04")
    assert _has_line(out, "candidate_cot", "ok", "2026-12-01")
    assert _has_line(out, "prices", "마지막 날짜", "마감된 최신 거래일", "2026-12-04")
    assert "가격이 늦다" not in out


def test_main_reports_stale_prices_and_exits_1_across_weekend(monkeypatch, tmp_path, capsys):
    """가격의 마지막 날짜가 마감된 최신 거래일(금요일)보다 오래되면 '가격이 늦다'를 출력하고 1을 돌려준다."""
    def fake_source_jobs():
        yield "prices", lambda start, end: pd.DataFrame({
            "date": pd.to_datetime(["2026-12-02", "2026-12-03"]), "close": [248.0, 250.0],
        }), ["close"], date(2026, 12, 1)

    def fake_candidate_jobs():
        yield "candidate_vix", lambda start, end: pd.DataFrame({
            "date": pd.to_datetime(["2026-12-04"]), "value": [15.0],
        }), ["value"], date(2026, 12, 1)

    monkeypatch.setattr(sources, "SOURCES_DIR", tmp_path)
    monkeypatch.setattr(sources, "source_jobs", fake_source_jobs)
    monkeypatch.setattr(sources, "candidate_jobs", fake_candidate_jobs)

    code = sources.main(now=datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc))
    out = capsys.readouterr().out

    assert code == 1
    assert _has_line(out, "prices", "마지막 날짜", "마감된 최신 거래일", "2026-12-03", "2026-12-04")
    assert "가격이 늦다" in out


@pytest.mark.parametrize("failing_group", ["operational", "candidate"])
def test_main_exits_1_when_any_source_fails_and_prints_last_valid_date(monkeypatch, tmp_path, capsys, failing_group):
    """가격이 최신이어도 운영·후보 소스 중 하나가 실패하면 기존 마지막 유효 날짜를 출력하고 1을 돌려준다."""
    failing_name = "macro_rate" if failing_group == "operational" else "candidate_vix"
    pd.DataFrame({
        "date": pd.to_datetime(["2026-12-02", "2026-12-03"]),
        "value": [4.2, np.nan],
    }).to_parquet(tmp_path / f"{failing_name}.parquet", index=False)

    def fail(start, end):
        raise sources.SourceError("HTTP 503")

    def fake_source_jobs():
        yield "prices", lambda start, end: pd.DataFrame({
            "date": pd.to_datetime(["2026-12-04"]), "close": [255.0],
        }), ["close"], date(2026, 12, 1)
        if failing_group == "operational":
            yield "macro_rate", fail, ["value"], date(2026, 12, 1)

    def fake_candidate_jobs():
        if failing_group == "candidate":
            yield "candidate_vix", fail, ["value"], date(2026, 12, 1)
            yield "candidate_dollar", fail, ["close"], date(2026, 12, 1)  # 기존 파일이 없는 실패 소스
        else:
            yield "candidate_vix", lambda start, end: pd.DataFrame({
                "date": pd.to_datetime(["2026-12-04"]), "value": [15.0],
            }), ["value"], date(2026, 12, 1)

    monkeypatch.setattr(sources, "SOURCES_DIR", tmp_path)
    monkeypatch.setattr(sources, "source_jobs", fake_source_jobs)
    monkeypatch.setattr(sources, "candidate_jobs", fake_candidate_jobs)

    code = sources.main(now=datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc))
    out = capsys.readouterr().out

    assert code == 1
    assert _has_line(out, "prices", "ok", "2026-12-04")
    assert _has_line(out, failing_name, "failed", "2026-12-02")
    if failing_group == "candidate":
        assert _has_line(out, "candidate_dollar", "failed")
    assert "가격이 늦다" not in out


def test_main_exits_1_when_prices_are_newer_than_latest_closed_session(monkeypatch, tmp_path, capsys):
    """저장된 가격의 마지막 날짜가 마감된 최신 거래일보다 늦으면(마감 전 봉 등) 이유를 출력하고 1을 돌려준다."""
    pd.DataFrame({
        "date": pd.to_datetime(["2019-12-03"]),
        "close": [101.0],
    }).to_parquet(tmp_path / "prices.parquet", index=False)

    def fake_source_jobs():
        yield "prices", lambda start, end: pd.DataFrame({
            "date": pd.to_datetime(["2019-12-02"]), "close": [100.0],
        }), ["close"], date(2019, 11, 1)

    monkeypatch.setattr(sources, "SOURCES_DIR", tmp_path)
    monkeypatch.setattr(sources, "source_jobs", fake_source_jobs)
    monkeypatch.setattr(sources, "candidate_jobs", lambda: iter(()))

    # 2019-12-03 22:00 UTC → 23:00 UTC 마감 전이라 마감된 최신 거래일은 2019-12-02
    code = sources.main(now=datetime(2019, 12, 3, 22, 0, tzinfo=timezone.utc))
    out = capsys.readouterr().out

    assert code == 1
    lines = out.splitlines()
    summary_index = next(
        i for i, line in enumerate(lines)
        if all(token in line for token in ("prices", "마지막 날짜", "마감된 최신 거래일", "2019-12-03", "2019-12-02"))
    )
    trailing = lines[summary_index].split("2019-12-02", 1)[1].strip()
    extra_lines = [line.strip() for line in lines[summary_index + 1:] if line.strip()]
    assert trailing or extra_lines
    assert "가격이 늦다" not in out


def test_main_continues_after_corrupted_parquet(monkeypatch, tmp_path, capsys):
    """수집 명령에서도 손상된 Parquet 파일 뒤의 운영·후보 소스가 정상 저장되고 손상 소스는 failed로 출력된다."""
    (tmp_path / "broken.parquet").write_bytes(b"broken")

    def fake_source_jobs():
        yield "broken", lambda start, end: pd.DataFrame({
            "date": pd.to_datetime(["2026-12-04"]), "value": [1.0],
        }), ["value"], date(2026, 12, 1)
        yield "prices", lambda start, end: pd.DataFrame({
            "date": pd.to_datetime(["2026-12-04"]), "close": [255.0],
        }), ["close"], date(2026, 12, 1)

    def fake_candidate_jobs():
        yield "candidate_vix", lambda start, end: pd.DataFrame({
            "date": pd.to_datetime(["2026-12-04"]), "value": [15.0],
        }), ["value"], date(2026, 12, 1)

    monkeypatch.setattr(sources, "SOURCES_DIR", tmp_path)
    monkeypatch.setattr(sources, "source_jobs", fake_source_jobs)
    monkeypatch.setattr(sources, "candidate_jobs", fake_candidate_jobs)

    code = sources.main(now=datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc))
    out = capsys.readouterr().out

    assert code == 1
    assert (tmp_path / "prices.parquet").exists()
    assert (tmp_path / "candidate_vix.parquet").exists()
    assert _has_line(out, "broken", "failed")
    assert _has_line(out, "prices", "ok", "2026-12-04")
    assert _has_line(out, "candidate_vix", "ok", "2026-12-04")


def test_main_handles_unparseable_date_parquet_and_finishes_report(monkeypatch, tmp_path, capsys):
    """읽을 수 있지만 date 열이 날짜가 아닌 Parquet이 있어도 None으로 출력하고 뒤 소스·가격 대조까지 끝낸다."""
    pd.DataFrame({"date": ["not-a-date"], "value": [1.0]}).to_parquet(tmp_path / "broken.parquet", index=False)

    def fake_fetch(start, end):
        return pd.DataFrame({"date": pd.to_datetime(["2019-12-02"]), "close": [100.0], "value": [1.0]})

    def fake_source_jobs():
        yield "prices", fake_fetch, ["close"], date(2019, 11, 1)
        yield "broken", fake_fetch, ["value"], date(2019, 11, 1)
        yield "next", fake_fetch, ["value"], date(2019, 11, 1)

    monkeypatch.setattr(sources, "SOURCES_DIR", tmp_path)
    monkeypatch.setattr(sources, "source_jobs", fake_source_jobs)
    monkeypatch.setattr(sources, "candidate_jobs", lambda: iter(()))

    code = sources.main(now=datetime(2019, 12, 3, 22, 0, tzinfo=timezone.utc))
    out = capsys.readouterr().out

    assert code == 1
    assert (tmp_path / "next.parquet").exists()
    assert _has_line(out, "prices", "ok", "2019-12-02")
    assert _has_line(out, "broken", "failed", "None")
    assert _has_line(out, "next", "ok", "2019-12-02")
    assert _has_line(out, "prices", "마지막 날짜", "마감된 최신 거래일", "2019-12-02")


def test_softs_settings_define_five_assets_with_contract_fields():
    """설정의 softs 항목이 다섯 자산의 기호·COT 코드·인도월·LTD 규칙·cot_skip을 계약대로 담는다."""
    from coffee.config import SETTINGS

    softs = SETTINGS["softs"]
    assert list(softs) == ["KC", "SB", "CC", "CT", "OJ"]

    expected = {
        "KC": {"symbol": "KC=F", "cot_market_code": "083731", "delivery_months": [3, 5, 7, 9, 12], "ltd_month_shift": 0, "ltd_from_end": 9},
        "SB": {"symbol": "SB=F", "cot_market_code": "080732", "delivery_months": [3, 5, 7, 10], "ltd_month_shift": -1, "ltd_from_end": 1},
        "CC": {"symbol": "CC=F", "cot_market_code": "073732", "delivery_months": [3, 5, 7, 9, 12], "ltd_month_shift": 0, "ltd_from_end": 12},
        "CT": {"symbol": "CT=F", "cot_market_code": "033661", "delivery_months": [3, 5, 7, 10, 12], "ltd_month_shift": 0, "ltd_from_end": 17},
        "OJ": {"symbol": "OJ=F", "cot_market_code": "040701", "delivery_months": [1, 3, 5, 7, 9, 11], "ltd_month_shift": 0, "ltd_from_end": 15},
    }
    for asset, spec in expected.items():
        actual = softs[asset]
        for key, value in spec.items():
            assert actual[key] == value
        assert isinstance(actual["cot_skip"], list)
        for day in actual["cot_skip"]:
            assert isinstance(date.fromisoformat(day), date)


def test_fetch_cot_accepts_optional_market_code(monkeypatch):
    """fetch_cot은 market_code를 주면 그 시장을, 주지 않으면 설정의 Coffee C를 조회한다."""
    from coffee.config import SETTINGS

    calls = []

    def fake_get(url, params=None, **kwargs):
        calls.append((url, params))
        return FakeResponse(text=COT_CSV)

    monkeypatch.setattr(sources, "_get", fake_get)

    default_code = SETTINGS["candidates"]["cot"]["market_code"]
    start, end = date(2019, 3, 1), date(2019, 3, 31)

    default_frame = sources.fetch_cot(start, end)
    custom_frame = sources.fetch_cot(start, end, market_code="080732")

    assert set(default_frame.columns) == COT_COLUMNS
    assert set(custom_frame.columns) == COT_COLUMNS
    assert len(custom_frame) == 2

    assert f"cftc_contract_market_code='{default_code}'" in calls[0][1]["$where"]
    assert "cftc_contract_market_code='080732'" in calls[1][1]["$where"]
    assert f"cftc_contract_market_code='{default_code}'" not in calls[1][1]["$where"]


def test_softs_jobs_return_eight_non_kc_jobs_and_leave_existing_jobs_unchanged(monkeypatch):
    """softs_jobs는 KC를 뺀 네 자산의 가격·COT 목록 8개를 내고, 운영·후보 목록은 Run 전과 같다."""
    from coffee.config import REGIONS, SETTINGS

    yahoo_calls, cot_calls = [], []

    def fake_yahoo(symbol, start, end):
        yahoo_calls.append((symbol, start, end))
        return pd.DataFrame({"date": [pd.Timestamp(start)], "close": [100.0]})

    def fake_cot(start, end, market_code=None):
        cot_calls.append((start, end, market_code))
        return pd.DataFrame({"date": [pd.Timestamp(start)], "noncomm_long": [1.0], "noncomm_short": [1.0],
                             "comm_long": [1.0], "comm_short": [1.0], "open_interest": [2.0]})

    monkeypatch.setattr(sources, "fetch_yahoo", fake_yahoo)
    monkeypatch.setattr(sources, "fetch_cot", fake_cot)

    jobs = list(sources.softs_jobs())
    assert len(jobs) == 8

    expected_names = [
        "soft_sb_prices", "soft_sb_cot",
        "soft_cc_prices", "soft_cc_cot",
        "soft_ct_prices", "soft_ct_cot",
        "soft_oj_prices", "soft_oj_cot",
    ]
    assert [name for name, *_ in jobs] == expected_names

    collect_start = date.fromisoformat(SETTINGS["collect_start"])
    start, end = date(2020, 1, 1), date(2020, 1, 10)
    for name, fetch, columns, job_start in jobs:
        assert callable(fetch)
        assert job_start == collect_start
        if name.endswith("_prices"):
            assert columns == ["close"]
        else:
            assert columns == COT_VALUE_COLUMNS
        fetch(start, end)

    assert yahoo_calls == [
        ("SB=F", start, end),
        ("CC=F", start, end),
        ("CT=F", start, end),
        ("OJ=F", start, end),
    ]
    assert cot_calls == [
        (start, end, "080732"),
        (start, end, "073732"),
        (start, end, "033661"),
        (start, end, "040701"),
    ]

    expected_operational = [
        "prices", "fx_cop", "macro_brl", "macro_rate", "macro_oil", "macro_freight", "enso",
        *[f"weather_{region['id']}" for region in REGIONS],
    ]
    operational_names = [name for name, *_ in sources.source_jobs()]
    candidate_names = [name for name, *_ in sources.candidate_jobs()]

    assert operational_names == expected_operational
    assert candidate_names == ["candidate_dollar", "candidate_vix", "candidate_cot"]
    assert set(expected_names).isdisjoint(operational_names)
    assert set(expected_names).isdisjoint(candidate_names)
