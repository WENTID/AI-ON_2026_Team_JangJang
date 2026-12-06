"""AI 호출 실패 사유 구분, API 키 값 정리 테스트. 네트워크를 쓰지 않는다.
실행: .venv\\Scripts\\python -m pytest
"""
from google.genai import errors

from app import ai_judge, config
from app.analyzer import analyze
from tests.test_context import EVENT_HTML
from tests.test_rules import fake_snapshot


def client_error(code: int, status: str, message: str, reason: str | None = None) -> errors.ClientError:
    """Gemini가 돌려주는 오류 응답과 같은 모양의 오류를 만든다."""
    details = [{"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": reason}] if reason else []
    return errors.ClientError(code, {"error": {"code": code, "message": message, "status": status, "details": details}})


def test_400_is_split_by_cause():
    """코드 400은 원인이 여러 가지다. 모두 'API 키 확인'으로 안내하면 키가 아닌 원인일 때 키만 다시 발급받게 된다. (12/7)"""
    bad_key = client_error(400, "INVALID_ARGUMENT", "API key not valid. Please pass a valid API key.", "API_KEY_INVALID")
    region = client_error(400, "FAILED_PRECONDITION", "User location is not supported for the API use.")
    bad_request = client_error(400, "INVALID_ARGUMENT", "temperature must be in the range [0.0, 2.0].")
    assert "API 키가 올바르지 않음" in ai_judge.explain_error(bad_key)
    assert "지역" in ai_judge.explain_error(region) and "키" not in ai_judge.explain_error(region)
    assert "요청 형식" in ai_judge.explain_error(bad_request) and "키" not in ai_judge.explain_error(bad_request)


def test_other_client_errors():
    unauth = client_error(401, "UNAUTHENTICATED", "API key not valid. Please pass a valid API key.", "ACCESS_TOKEN_TYPE_UNSUPPORTED")
    assert "API 키가 올바르지 않음 (코드 401)" in ai_judge.explain_error(unauth)
    assert "사용 권한" in ai_judge.explain_error(client_error(403, "PERMISSION_DENIED", "Your API key was reported as leaked."))
    assert "한도" in ai_judge.explain_error(client_error(429, "RESOURCE_EXHAUSTED", "Quota exceeded."))
    assert "모델" in ai_judge.explain_error(client_error(404, "NOT_FOUND", "models/x is not found"))


def test_error_log_hides_api_key(monkeypatch, caplog):
    """오류 원문에 키가 섞여 나와도 서버 기록에는 남기지 않는다."""
    monkeypatch.setenv("GEMINI_API_KEY", "AQ.secret-key-value")
    with caplog.at_level("WARNING", logger="uvicorn.error"):
        ai_judge.explain_error(ValueError("Illegal header value b'AQ.secret-key-value'"))
    assert "AQ.secret-key-value" not in caplog.text and "<키>" in caplog.text


def test_env_cleans_pasted_key(monkeypatch):
    """배포 화면에 키를 붙여넣을 때 생기기 쉬운 실수(공백·줄바꿈, '이름=값' 통째로, 따옴표)를 걸러 낸다."""
    for pasted in ("AQ.abc123", "  AQ.abc123\n", '"AQ.abc123"', "'AQ.abc123'", "GEMINI_API_KEY=AQ.abc123",
                   'GEMINI_API_KEY="AQ.abc123"', "AQ.abc\n123"):
        monkeypatch.setenv("GEMINI_API_KEY", pasted)
        assert config.env("GEMINI_API_KEY") == "AQ.abc123", pasted
    monkeypatch.delenv("GEMINI_API_KEY")
    assert config.env("GEMINI_API_KEY") == ""


def test_notice_failure_reason_is_reading_error(monkeypatch):
    """안내문 읽기가 실패해 Jev가 사진을 직접 판정한 경우, '안내문을 읽지 못했어요'의 사유는 읽기 실패 사유여야 한다.
    (예전: 사유 자리에 Jev 판정 문구가 들어가 '읽지 못했어요 (목적이 다름…)'이 됐다)"""
    from app import context, jev, notice
    monkeypatch.setattr(context, "image_path", lambda image_id: "x" if image_id else None)
    monkeypatch.setattr(notice, "read_notice", lambda image_id: {"status": "error", "error": "AI 사용 한도를 넘음"})
    monkeypatch.setattr(notice, "_shrink", lambda path: b"jpeg-bytes")
    monkeypatch.setattr(jev, "ask", lambda st, questions, **kw: {"status": "ok", "answers": {
        "match": {"type": "choice", "choice": "불일치", "probabilities": {"일치": 0.02, "불일치": 0.97}},
        "sticker": {"type": "noul", "noul": 0.1}}})
    snap = fake_snapshot("https://qr-demo.onrender.com/demo-site/event", EVENT_HTML, created="2024-01-01T00:00:00Z")
    r = analyze(snap, use_ai=False, context_image_id="img1")
    assert r["context"]["engine"] == "Jev (사진 직접)"
    assert "QR 안내문 사진을 읽지 못했어요 (AI 사용 한도를 넘음)" in r["failures"]
