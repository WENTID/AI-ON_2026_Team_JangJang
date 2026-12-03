"""테스트 공통 설정. 단위 테스트는 네트워크를 쓰지 않는다."""
import pytest

from app import official_check

REAL_VERIFY = official_check.verify  # 2차 확인 자체를 시험하는 테스트가 쓴다


@pytest.fixture(autouse=True)
def _no_official_lookup(monkeypatch):
    """공식 주소 직접 확인(2차)은 실제 도메인 조회·접속을 하므로, 테스트에서는 기본으로 '확인 안 됨'을 돌려준다."""
    monkeypatch.setattr(official_check, "verify",
                        lambda domain, claimed: {"verified": False, "how": "테스트에서는 조회하지 않음", "cached": False})
