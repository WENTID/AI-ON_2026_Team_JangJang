"""AI 검사 자율 영역 테스트. Gemini 응답은 가짜로 바꿔 넣어 네트워크 없이 검사한다.
실행: .venv\Scripts\python -m pytest
"""
import pytest

from app import config, cross_check

NOTICE_TEXT = "공영주차장 요금 정산 안내\n주차요금 2,000원\n문의 02-123-4567"
PAGE = {"title": "주차요금 결제", "text": "결제 금액 15,000원을 입력하세요. 고객센터 010-9999-0000", "requested_info": ["카드번호"]}
NOTICE = {"text": NOTICE_TEXT}


def finding(sev="높음", ne="주차요금 2,000원", pe="결제 금액 15,000원", persp="금액·요금"):
    return {"perspective": persp, "description": "안내문 금액과 페이지 금액이 다름",
            "notice_evidence": ne, "page_evidence": pe, "severity": sev}


@pytest.fixture
def fake_gemini(monkeypatch):
    state = {"findings": [finding()], "calls": []}

    def fake_ask(image_id, notice_text, page_info, wait=False):
        state["calls"].append({"notice_text": notice_text, "page_info": page_info})
        return {"status": "ok", "findings": state["findings"]}
    monkeypatch.setattr(cross_check, "_ask", fake_ask)
    return state


def run(notice=NOTICE, **kw):
    return cross_check.analyze_cross("img1" if notice else None, notice, page=PAGE, final_domain="pay.example", **kw)


def test_quote_must_exist_in_source():
    assert cross_check.quote_found("주차요금 2,000원", NOTICE_TEXT)
    assert cross_check.quote_found("주차 요금 2000원", NOTICE_TEXT)         # 공백·쉼표 차이는 허용
    assert not cross_check.quote_found("주차요금 5,000원", NOTICE_TEXT)     # 숫자가 다르면 불통과
    kept, dropped = cross_check.verify(
        [finding(), finding(pe="계좌번호 123-45"), finding(ne="", pe="")], NOTICE_TEXT, cross_check.page_text_of(PAGE))
    assert len(kept) == 1 and len(dropped) == 2  # 지어낸 인용·근거 없는 발견은 제외


def test_grades_convert_to_points_within_area_cap(fake_gemini):
    c = config.settings()["cross_check"]
    r = run()
    assert r["status"] == "ok" and r["with_notice"] and r["signal"]["points"] == c["points"]["높음"]
    assert r["signal"]["id"] == "ai_cross_finding" and r["signal"]["tier"] == "weak"
    # 여러 건이어도 영역 상한(max_points)까지만
    fake_gemini["findings"] = [finding(), finding(sev="중간", ne="문의 02-123-4567", pe="고객센터 010-9999-0000",
                                                  persp="연락처·계좌")]
    r = run()
    assert len(r["findings"]) == 2 and r["signal"]["points"] == c["max_points"]
    fake_gemini["findings"] = [finding(sev="낮음")]
    assert run()["signal"]["points"] == c["points"]["낮음"]
    fake_gemini["findings"] = []
    r = run()
    assert r["status"] == "ok" and r["signal"] is None


def test_runs_without_notice_on_page_only(fake_gemini):
    """링크 직접 입력·단순 QR처럼 안내문이 없어도 페이지만 보고 검사한다. (모든 입력에 적용)"""
    fake_gemini["findings"] = [finding(ne="", pe="결제 금액 15,000원", persp="금전 요구")]
    r = run(notice=None)
    assert r["status"] == "ok" and not r["with_notice"] and len(r["findings"]) == 1
    assert fake_gemini["calls"][0]["notice_text"] is None
    # 안내문이 없는데 안내문 근거를 인용하면(지어낸 것) 제외
    fake_gemini["findings"] = [finding()]
    r = run(notice=None)
    assert r["findings"] == [] and r["dropped"] == 1


def test_domain_can_be_quoted_as_page_evidence(fake_gemini):
    fake_gemini["findings"] = [finding(ne="", pe="pay.example", persp="기관 사칭")]
    assert len(run(notice=None)["findings"]) == 1


def test_ai_is_not_given_rule_results(fake_gemini):
    """더블체크: AI에게 규칙·1차 검사 결과를 주지 않는다. 페이지 정보와 안내문 글자만 준다."""
    run()
    call = fake_gemini["calls"][0]
    assert set(call["page_info"]) == {"도메인", "제목", "본문 일부", "입력란"} and call["notice_text"] == NOTICE_TEXT
    assert "이미 검사한 항목" not in cross_check._prompt(True) + cross_check._prompt(False)
    assert "금액·요금" in cross_check._prompt(True) and "금액·요금" not in cross_check._prompt(False)  # 안내문 관점은 사진이 있을 때만


def test_skipped_when_ai_off_or_obvious(fake_gemini):
    assert run(use_ai=False)["status"] == "skipped"
    r = run(skip="신뢰 사이트라 AI 분석 생략")
    assert r["status"] == "skipped" and r["message"] == "신뢰 사이트라 AI 분석 생략"
    r = cross_check.analyze_cross(None, None, page=None, final_domain="x")
    assert r["status"] == "skipped" and fake_gemini["calls"] == []


# ---------- 하네스 보완 (12/8): 출력 문장 고정·등급 인정 기준·주소 기준 캐시·지시문 방어 ----------
def test_output_sentence_is_fixed_not_ai_text(fake_gemini):
    """점검 결과에 나가는 문장은 AI가 쓴 설명이 아니라 관점별로 정해 둔 문장 + 인용 근거."""
    r = run()
    f = r["findings"][0]
    assert f["message"] == cross_check.fixed_message("금액·요금") and f["message"] != f["description"]
    assert f["message"] in r["signal"]["detail"] and "결제 금액 15,000원" in r["signal"]["detail"]
    assert f["description"] not in r["signal"]["detail"]
    assert cross_check.fixed_message("기타") == config.settings()["cross_check"]["other_message"]


def test_high_grade_needs_checkable_fact(fake_gemini):
    """AI가 '높음'을 골라도 확인되는 사실이 없으면 '중간'으로 낮춘다."""
    c = config.settings()["cross_check"]
    # 페이지에서 인용한 근거 없이 안내문 인용뿐 → 낮춤
    fake_gemini["findings"] = [finding(pe="")]
    r = run()
    assert r["findings"][0]["severity"] == "중간" and r["findings"][0]["severity_ai"] == "높음" and r["lowered"] == 1
    assert r["signal"]["points"] == c["points"]["중간"]
    # '정보 요구'는 페이지에 실제 입력란이 있어야 '높음'
    fake_gemini["findings"] = [finding(ne="", pe="결제 금액 15,000원", persp="정보 요구")]
    assert run(notice=None)["findings"][0]["severity"] == "높음"           # PAGE 에 입력란(카드번호) 있음
    no_input = {**PAGE, "requested_info": []}
    r = cross_check.analyze_cross(None, None, page=no_input, final_domain="pay.example")
    assert r["findings"][0]["severity"] == "중간" and r["lowered"] == 1


def test_same_url_reuses_ai_answer(fake_gemini, tmp_path, monkeypatch):
    """실시간 분석: 같은 주소는 AI에게 다시 묻지 않고 같은 결과를 돌려준다. (페이지 내용이 조금 달라져도)"""
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    first = run(url="https://pay.example/a")
    fake_gemini["findings"] = []                                             # AI가 이번엔 다른 답을 하더라도
    changed = {**PAGE, "text": PAGE["text"] + " 접속 시각 12:00:01"}
    again = cross_check.analyze_cross("img1", NOTICE, page=changed, final_domain="pay.example", url="https://pay.example/a")
    assert len(fake_gemini["calls"]) == 1 and again["findings"] == first["findings"]
    assert len(run(url="https://pay.example/b")["findings"]) == 0 and len(fake_gemini["calls"]) == 2  # 다른 주소는 새로 묻는다
    assert len(run()["findings"]) == 0 and len(fake_gemini["calls"]) == 3     # url 을 주지 않으면(검증) 쓰지 않는다


def test_prompts_tell_ai_to_ignore_instructions_in_page():
    from app import ai_judge
    for prompt in (cross_check._prompt(True), cross_check._prompt(False), ai_judge.SYSTEM_PROMPT):
        assert "따르지 않는다" in prompt
