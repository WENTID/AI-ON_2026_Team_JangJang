"""공식 주소 직접 확인 (공식 주소 대조 킬 스위치의 2차 확인, 12/4 팀 결정).

AI가 답한 '공식 주소'가 브랜드 목록·신뢰 사이트 목록에 없을 때(덜 알려진 서비스), 그 주소가 실제로 있는 사이트인지 서버가 직접 확인한다.
검색 API를 쓰지 않는다(새 API 키·한도 없음). 이미 쓰는 기능 두 가지만 쓴다.
  ① 도메인 등록일 조회(RDAP): 등록된 지 min_age_days 이상이면 실제 사이트로 본다. 그보다 새 도메인이면 공식 주소로 보지 않는다.
  ② 등록일을 알 수 없을 때만: 안전 접속(app.fetcher)으로 접속해 제목에 서비스 이름이나 도메인 이름이 있으면 실제 사이트로 본다.
확인된 결과는 data/ai_cache/official 에 저장해 다시 쓴다(검증 스크립트를 다시 돌려도 같은 결과). 확인되지 않은 결과는 cache_days 동안만 다시 쓴다.
조회·접속이 실패하면 '확인 안 됨'으로 처리하고 저장하지 않는다. (킬 스위치는 걸지 않고 기존 점수로만 반영)
"""
import hashlib
import json
import re
import time

from . import config, lookups
from .urls import domain_label


def _cfg() -> dict:
    return config.settings()["ai"].get("official_lookup", {})


def _norm(text: str) -> str:
    return re.sub(r"[\W_]+", "", (text or "").lower())


def _check(domain: str, claimed: str) -> dict:
    """실제 조회. 반환: {"verified": bool, "how": 설명, "final": 확정 결과인지(False 면 일시 실패라 저장하지 않음)}"""
    info = lookups.lookup_domain(domain)
    age = lookups.age_days(info.get("created")) if info.get("created") else None
    if age is not None:
        if age >= _cfg().get("min_age_days", 365):
            years = age // 365
            return {"verified": True, "how": f"등록된 지 {years}년 된 사이트" if years else f"등록된 지 {age}일 된 사이트", "final": True}
        return {"verified": False, "how": f"등록된 지 {age}일밖에 안 된 주소", "final": True}
    from .fetcher import fetch
    from .page import extract
    trace = fetch("https://" + domain)
    if trace.get("error") or (trace.get("status") or 0) >= 400 or not trace.get("html"):
        return {"verified": False, "how": "등록일을 알 수 없고 접속도 확인하지 못함", "final": False}
    title = _norm(extract(trace["html"], trace.get("final_url") or "https://" + domain)["title"])
    names = [n for n in (_norm(claimed), _norm(domain_label(domain))) if len(n) >= 3]
    if title and any(n in title for n in names):
        return {"verified": True, "how": "접속해 보니 같은 이름의 사이트가 운영 중", "final": True}
    return {"verified": False, "how": "접속은 되지만 같은 이름의 사이트인지 확인하지 못함", "final": True}


def verify(domain: str, claimed: str) -> dict:
    """공식 주소 추정(domain)이 실제로 있는 사이트인지. 실패해도 예외를 내지 않는다."""
    cfg = _cfg()
    if not cfg.get("enabled", True) or not domain:
        return {"verified": False, "how": "직접 확인 꺼짐", "cached": False}
    key = hashlib.sha1(json.dumps([domain, _norm(claimed)], ensure_ascii=False).encode("utf-8")).hexdigest()
    cache = config.DATA_DIR / "ai_cache" / "official" / f"{key}.json"
    if cache.exists():
        saved = json.loads(cache.read_text(encoding="utf-8"))
        if saved["verified"] or time.time() - saved.get("at", 0) < cfg.get("cache_days", 7) * 86400:
            return {**saved, "cached": True}
    try:
        result = _check(domain, claimed)
    except Exception as e:  # noqa: BLE001 - 조회·접속이 실패해도 나머지 분석은 계속
        return {"verified": False, "how": f"직접 확인 실패 ({type(e).__name__})", "cached": False}
    if result.pop("final"):
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps({**result, "domain": domain, "at": time.time()}, ensure_ascii=False), encoding="utf-8")
    return {**result, "cached": False}
