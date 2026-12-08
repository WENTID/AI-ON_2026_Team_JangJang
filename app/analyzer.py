"""분석 파이프라인: 스냅샷 → 규칙 신호 수집 → AI 검사(사칭 판별 + 자율 영역, 동시에 실행) → 맥락 비교 → 점수·판정 → 결과.

실시간 분석과 검증 스크립트가 같은 함수를 쓴다.
검증할 때는 use_db / use_whitelist / use_ai 로 DB·신뢰 목록·AI를 켜고 끄며 효과를 비교한다.
"""
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qsl, urlsplit

from . import ai_judge, config, hierarchy, official_check
from .brand import brands_in_text, find_brand, find_lookalike, official_brand
from .context import analyze_context, readable_notice
from .cross_check import analyze_cross
from .lookups import age_days
from .page import SENSITIVE_KINDS, extract
from .scoring import VERDICT_LABEL, make_signal, score
from .urls import domain_label, host_matches, hostname, is_ip, registrable, subdomain, suffix

# AI 검사의 자율 영역은 사칭 판별과 서로 독립이라 동시에 실행한다. (기다리는 시간을 호출 한 번 수준으로)
_ai_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="ai-check")

CERT_PROBLEM = {
    "expired": "인증서가 만료됨",
    "hostname_mismatch": "인증서의 도메인이 접속 주소와 다름",
    "self_signed": "공인되지 않은(자체 서명) 인증서",
    "untrusted": "신뢰할 수 없는 기관이 발급한 인증서",
    "other": "인증서 오류",
}


def url_structure_signals(url: str) -> list[dict]:
    """URL 모양만 보고 판단하는 약한 신호들."""
    spec = config.scoring()["signals"]
    parts = urlsplit(url)
    host = hostname(url)
    found = []
    if len(url) >= spec["long_url"]["min_length"]:
        found.append(make_signal("long_url", f"주소 길이가 {len(url)}자로 매우 김"))
    depth = len([p for p in subdomain(host).split(".") if p]) if not is_ip(host) else 0
    if depth >= spec["many_subdomains"]["min_count"]:
        found.append(make_signal("many_subdomains", f"주소 앞부분이 {depth}단계로 지나치게 많음 ({host})"))
    encoded = url.count("%") + sum(url.count(c) for c in "~!$*'|^`")
    if encoded >= spec["encoded_chars"]["min_count"]:
        found.append(make_signal("encoded_chars", f"알아보기 힘든 기호가 {encoded}개 들어 있음"))
    if "@" in parts.netloc:
        found.append(make_signal("at_symbol", "주소에 @가 있어 실제 접속 주소를 헷갈리게 함"))
    n_params = len(parse_qsl(parts.query, keep_blank_values=True))
    if n_params >= spec["many_params"]["min_count"]:
        found.append(make_signal("many_params", f"주소 뒤에 붙은 정보가 {n_params}개로 많음"))
    if "xn--" in host:
        found.append(make_signal("punycode", f"비슷하게 생긴 외국 글자로 만든 주소일 수 있음 ({host})"))
    tld = suffix(host).rsplit(".", 1)[-1] if not is_ip(host) else ""
    if tld in spec["suspicious_tld"]["tlds"]:
        found.append(make_signal("suspicious_tld", f"악용이 잦은 주소 끝자리(.{tld})"))
    return found


def ai_signal(result: dict, final_host: str) -> tuple[dict | None, str]:
    """AI 판단 결과와 실제 도메인을 비교해 신호를 만든다. (신호, 화면 표시용 설명)"""
    cfg = config.settings()["ai"]
    claimed = result.get("claimed_service")
    final_reg = registrable(final_host)
    if not claimed or result.get("confidence", 0) < cfg["min_confidence"]:
        return None, "특정 서비스를 표방하지 않는 페이지로 판단"
    brand = find_brand(claimed)
    guess = (result.get("official_domain_guess") or "").lower().strip()
    if brand:
        # 브랜드 목록에 있는 서비스(은행·택배 등)는 공식 도메인 목록으로만 엄격하게 비교한다. (AI가 속는 것 방지)
        officials = brand["official_domains"]
        genuine = host_matches(final_host, officials)
    elif guess:
        # 목록에 없는 서비스는 회사가 여러 도메인을 쓰는 경우가 많아 AI가 추정한 대표 도메인 하나로는 부족하다.
        # 도메인 이름이 같거나, AI가 실제 도메인을 그 회사 소유(테스트·데모·자회사 도메인 포함)로 판단하면 공식으로 본다.
        officials = [registrable(guess.split("/")[0])]
        genuine = (host_matches(final_host, officials) or domain_label(officials[0]) == domain_label(final_reg)
                   or result.get("domain_matches_service") is True)
    else:
        return None, f"'{claimed}'를 표방하지만 공식 도메인을 알 수 없어 비교하지 못함"
    if genuine:
        return None, f"'{claimed}' 운영 주체의 도메인으로 판단"
    sensitive = [i for i in result.get("requested_info", []) if i in SENSITIVE_KINDS]
    # 목록에 없는 서비스는 AI가 '운영 주체 도메인이 아님'이라고 분명히 답했을 때만 강한 신호로 반영한다.
    sure_mismatch = brand is not None or result.get("domain_matches_service") is False
    if sensitive and sure_mismatch:
        return make_signal("ai_impersonation",
                           f"'{claimed}'를 내세워 {', '.join(sensitive)}를 요구하지만, 실제 주소({final_reg})는 "
                           f"공식 주소({officials[0]})가 아님", source="AI 판단"), "사칭 의심"
    # AI가 '운영 주체의 도메인이 아님'이라고 확신 있게 답하면 강한 신호(단독으로 경고). 애매하거나
    # 브랜드 목록과 AI 판단이 엇갈리면(AI는 운영 주체라고 봄) 약한 신호로만 반영한다.
    if (result.get("domain_matches_service") is False
            and result.get("confidence", 0) >= cfg.get("mismatch_min_confidence", 0.8)):
        return make_signal("ai_brand_mismatch",
                           f"'{claimed}'를 내세우지만 AI 판단으로 실제 주소({final_reg})는 그 회사가 운영하는 주소가 아님 "
                           f"(공식 주소 추정: {officials[0]})", source="AI 판단"), "운영 주체 아님"
    return make_signal("ai_brand_claim",
                       f"'{claimed}'를 내세우지만 실제 주소({final_reg})는 공식 주소({officials[0]})가 아님",
                       source="AI 판단"), "공식 도메인 아님"


def official_mismatch_signal(result: dict, final_host: str, sig: dict | None, own_site: bool = False) -> dict | None:
    """공식 주소 대조(12/4 팀 결정, 킬 스위치). 사칭 판별의 하위 단계로 모든 입력에 적용한다.
    AI가 '운영 주체의 도메인이 아님'을 확신했고(sig 가 ai_impersonation·ai_brand_mismatch),
    그 서비스의 공식 주소가 실제로 따로 있는 것이 확인되면 점수와 관계없이 '위험'. 확인은 두 단계다.
      1차: 우리 목록(브랜드 목록 또는 신뢰 사이트 목록)에 있는지 대조 (추가 호출 없음)
      2차: 목록에 없으면 그 주소를 서버가 직접 확인 (app.official_check: 도메인 등록일, 안 되면 접속해 제목 확인)
    공식 주소를 AI 말만 믿지 않고 확인하므로(AI가 지어낸 주소는 걸러짐) 객관적 근거가 된다.
    확인되지 않은 서비스, AI가 운영 주체일 수도 있다고 본 경우는 발동하지 않고 기존 점수로만 반영한다.

    (12/7 변경) own_site 가 참이면 발동하지 않는다. own_site = 아무 정보도 입력받지 않는 페이지이고, 접속한 주소가
    만든 지 오래된(ai.official_exempt_min_age_days) 자체 도메인이며, 무료 호스팅·유명 사이트 유사 주소가 아닌 경우.
    회사가 교육·행사용으로 따로 쓰는 진짜 주소(예: SK쉴더스 루키즈 ssra.kr)를 AI가 '운영 주체의 주소가 아님'이라고
    답해 사칭으로 확정하는 오탐이 있었다. 이런 페이지는 킬 스위치 없이 기존 점수(ai_brand_mismatch)로만 반영한다.
    ('민감 정보를 요구할 때만 발동'하는 안은 저장본 측정에서 피싱 위험 판정이 77% → 41%로 떨어져 쓰지 않았다)"""
    if not sig or sig["id"] not in ("ai_impersonation", "ai_brand_mismatch"):
        return None
    if own_site:
        return None
    if not config.settings()["ai"].get("official_address_check", True):
        return None
    if result.get("domain_matches_service") is not False:
        return None
    claimed = result.get("claimed_service")
    brand = find_brand(claimed)
    if brand:
        official, where = brand["official_domains"][0], "브랜드 목록"
    else:
        guess = (result.get("official_domain_guess") or "").lower().strip()
        official, where = registrable(guess.split("/")[0]) if guess else "", "신뢰 사이트 목록"
        if not official:
            return None
        if not host_matches(official, config.whitelist()):
            checked = official_check.verify(official, claimed)  # 2차: 목록에 없으면 직접 확인
            if not checked["verified"]:
                return None
            return make_signal("ai_official_mismatch",
                               f"'{claimed}'를 내세우지만 실제 주소({registrable(final_host)})는 공식 주소({official})가 아님 "
                               f"(공식 주소 직접 확인: {checked['how']})", source="AI 판단 + 공식 주소 직접 확인")
    return make_signal("ai_official_mismatch",
                       f"'{claimed}'를 내세우지만 실제 주소({registrable(final_host)})는 공식 주소({official})가 아님 "
                       f"(공식 주소는 {where}에서 확인)", source="AI 판단 + 목록 대조")


# 30점 미만('안전' 판정)을 화면에서 세 단계로 나눠 안내한다. 판정·통계는 그대로 '안전'이다.
# 도구가 안전을 보장할 수 없으므로 '안전'이라고 단정하지 않는다.
SAFE_LEVELS = {
    "none": {"label": "정황 없음", "one_liner": "피싱 정황이 발견되지 않았습니다.", "action": ""},
    "minor": {"label": "정황 미약", "one_liner": "피싱 근거는 없고, 참고할 점만 일부 있습니다.", "action": ""},
    "check": {"label": "확인 권장", "one_liner": "피싱 근거는 부족하지만 의심되는 점이 있습니다.", "action": "공식 앱으로 접속하세요."},
}


def safe_level(score_value: int, thresholds: dict) -> str:
    if score_value <= 0:
        return "none"
    return "check" if score_value >= thresholds.get("check", 15) else "minor"


# 실패한 검사 → 결과 카드에 보여 줄 문장. {사유}에는 analyzer 가 모은 실패 이유가 들어간다.
FAILURE_TEXT = {
    "page": "페이지에 접속하지 못해 페이지 내용·AI 검사를 하지 못했어요 ({사유})",
    "ai": "AI로 가짜 페이지 여부를 확인하지 못했어요 ({사유})",
    "notice": "QR 안내문 사진을 읽지 못했어요 ({사유})",
    "context": "QR 안내문과 페이지의 목적을 비교하지 못했어요 ({사유})",
    "cross_check": "AI 추가 점검을 하지 못했어요 ({사유})",
    "db": "피싱 신고 목록을 확인하지 못했어요",
    "domain_age": "사이트가 만들어진 시기를 확인하지 못했어요",
    "cert": "인증서를 확인하지 못했어요",
}


def failure_messages(failed: set, unavailable: dict, trace: dict, fetched: bool) -> list[str]:
    """실패한 검사의 사유를 문장으로. 페이지 접속 실패면 그 때문에 못 한 AI 검사(사칭 판별·목적 비교·교차 분석)는
    한 문장으로 묶는다. (같은 원인을 여러 번 말하지 않게)"""
    out = []
    if not fetched:
        reason = trace["error"] or f"HTTP {trace['status']}"
        out.append(FAILURE_TEXT["page"].format(사유=reason))
    for key in ("notice", "ai", "context", "cross_check", "db", "domain_age", "cert"):
        if key not in failed or (not fetched and key in ("ai", "context", "cross_check")):
            continue
        out.append(FAILURE_TEXT[key].format(사유=unavailable.get(key) or "알 수 없는 오류"))
    return out


# 킬 스위치: 점수와 관계없이 '위험'으로 판정하는 사유. 위험도 점수는 그대로 두고, 결과 화면이 이 안내를 따로 크게 띄운다.
# (id → 제목, 안내 문구) phishing_db·ai_context_mismatch·ai_official_mismatch 는 점수 신호(tier=confirmed), malware_db 는 주의사항(escalate).
KILL_SWITCH_TEXT = {
    "phishing_db": ("피싱 신고 목록에 등록된 주소",
                    "피싱 사이트로 신고되어 목록에 올라 있는 주소예요. 접속하지 마세요."),
    "malware_db": ("악성 소프트웨어 배포 사이트",
                   "악성·원치 않는 소프트웨어를 퍼뜨리는 사이트로 등록돼 있어요. 접속하거나 파일을 받지 마세요."),
    "ai_context_mismatch": ("QR 안내문과 다른 페이지",
                            "QR 안내문이 말하는 목적과 실제로 열리는 페이지의 목적이 달라요. "
                            "누군가 QR을 바꿔 붙였을 수 있으니 정보를 입력하지 말고, 안내문의 기관에 직접 확인하세요."),
    "ai_official_mismatch": ("공식 주소가 아닌 사칭 페이지",
                             "잘 알려진 서비스인 것처럼 꾸몄지만, 그 서비스의 공식 주소가 아니에요. "
                             "아이디·비밀번호·카드번호를 입력하지 말고, 공식 앱이나 공식 주소로 직접 접속하세요."),
}


def kill_switches(risk_reasons: list[dict], notices: list[dict]) -> list[dict]:
    hit = [r["id"] for r in risk_reasons if r["tier"] == "confirmed"] + [n["id"] for n in notices if n.get("escalate")]
    return [{"id": i, "title": KILL_SWITCH_TEXT[i][0], "message": KILL_SWITCH_TEXT[i][1]}
            for i in dict.fromkeys(hit) if i in KILL_SWITCH_TEXT]


AGREEMENT_LABEL = {
    "both": "규칙과 AI가 모두 위험 신호를 확인했습니다. (신뢰도 높음)",
    "rule_only": "AI 의견 불일치: 규칙은 위험 신호를 찾았지만 AI는 찾지 못했습니다. (규칙 결과는 그대로 반영)",
    "ai_only": "AI만 의심 정황을 찾았습니다. (AI 결과는 정해진 상한 안에서만 반영)",
    "none": "규칙과 AI 모두 위험 신호를 찾지 못했습니다.",
    "not_run": "AI 검사를 하지 않아 규칙 결과와 비교하지 않았습니다.",
}


def agreement(signals: list[dict], ai_ran: bool) -> dict:
    """더블체크 결과 비교(11/27 팀 결정). 규칙과 AI는 서로의 결과를 모르는 채 판단하고, 비교는 프로그램이 한다.
    규칙 쪽 위험 = AI 신호를 뺀 점수만으로 '경고' 이상 / AI 쪽 위험 = AI 판단 신호가 하나라도 있음."""
    ai_ids = set(config.scoring().get("ai_signals", [])) | {"ai_context_mismatch", "ai_official_mismatch"}
    if not ai_ran:
        state = "not_run"
    else:
        rule_risk = score([s for s in signals if s["id"] not in ai_ids])["verdict"] != "safe"
        ai_risk = any(s["id"] in ai_ids for s in signals)
        state = "both" if rule_risk and ai_risk else "rule_only" if rule_risk else "ai_only" if ai_risk else "none"
    return {"state": state, "label": AGREEMENT_LABEL[state]}


def headline(phishing_verdict: str, malware: bool, notice_count: int, download: bool = False,
             level: str = "none") -> dict:
    """결과 화면 맨 위 문구. 피싱 판정과 기타 위협(악성코드 등)을 섞지 않는다.
    download: 실행·설치 파일 다운로드 신호가 있으면 비밀번호 입력 대신 '설치하지 말 것'을 안내한다."""
    # kind: 판정 카드 위 작은 글씨(위협 종류). 등급(위험/경고/정황 없음 등)은 큰 글씨 라벨이 따로 보여 주므로 넣지 않는다.
    if download and not malware and phishing_verdict in ("danger", "caution"):
        return {"kind": "앱 설치",
                "message": "QR이 실행·설치 파일 다운로드로 연결됩니다."}
    if malware and phishing_verdict == "danger":
        return {"kind": "피싱 + 악성코드",
                "message": "피싱 사이트일 가능성이 높고, 악성·원치 않는 소프트웨어 배포 사이트로도 등록되어 있습니다. 접속하지 마세요."}
    if malware:
        return {"kind": "악성코드",
                "message": "피싱 정황은 뚜렷하지 않지만, 악성·원치 않는 소프트웨어를 퍼뜨리는 사이트로 등록되어 있습니다. "
                           "접속하거나 파일을 받지 마세요."}
    if phishing_verdict == "danger":
        return {"kind": "피싱",
                "message": "피싱 사이트일 가능성이 높습니다. 아이디·비밀번호·금융정보를 입력하지 마세요."}
    if phishing_verdict == "caution":
        return {"kind": "피싱",
                "message": "피싱으로 단정할 수는 없지만 의심 정황이 있습니다. 개인정보를 입력하기 전에 주소를 다시 확인하세요."}
    message = SAFE_LEVELS[level]["one_liner"]
    if notice_count:
        message += f" 다만 피싱과 별개로 확인이 필요한 점이 {notice_count}건 있습니다."
    return {"kind": "피싱", "message": message}


def analyze(snap: dict, *, use_ai: bool = True, use_db: bool = True, use_whitelist: bool = True,
            ai_wait: bool = False, ai_url_cache: bool = False, context_image_id: str | None = None) -> dict:
    """ai_url_cache: 실시간 분석에서 같은 URL의 AI 결과를 재사용 (검증 스크립트는 끔: 저장본 내용 기준 캐시만 사용)"""
    settings = config.settings()
    spec = config.scoring()["signals"]
    trace = snap["trace"]
    input_url, final_url = snap["url"], trace["final_url"]
    in_host, fin_host = hostname(input_url), hostname(final_url)
    in_reg, fin_reg = registrable(in_host), registrable(fin_host)
    page = extract(snap["html"], final_url) if snap.get("html") else None
    signals: list[dict] = []
    notices: list[dict] = []

    # 검사 순서는 판정 위계(config/rules_hierarchy.json)의 예방 수칙 순서를 따른다.
    # 단, AI 사칭 판별은 규칙 점수로 호출 여부를 정하므로 규칙 검사가 모두 끝난 뒤에 한다.

    # ======== 수칙 1. 접속 주소가 공식 주소인지 확인 ========
    # ---- 피싱 DB ----
    sb = snap["safe_browsing"]
    if use_db:
        sources = []
        if any(m["threat_type"] == "SOCIAL_ENGINEERING" for m in sb["matches"]):
            sources.append("Google Safe Browsing")
        if snap["phish_feed"]["matches"]:
            sources.append("OpenPhish")
        if sources:
            signals.append(make_signal("phishing_db", f"{', '.join(sources)} 피싱 목록에 등록된 주소", source="DB"))

    # ---- URL 구조 ----
    seen = set()
    for url in dict.fromkeys([input_url, final_url]):
        for sig in url_structure_signals(url):
            if sig["id"] not in seen:
                seen.add(sig["id"])
                signals.append(sig)
    if is_ip(in_host) or is_ip(fin_host):
        signals.append(make_signal("ip_host", f"이름 대신 숫자로만 된 주소({fin_host if is_ip(fin_host) else in_host})로 접속"))
    if host_matches(in_host, settings["shorteners"]) and fin_reg != in_reg:
        same_brand = official_brand(in_host) and official_brand(in_host) is official_brand(fin_host)
        if not same_brand and not trace["error"]:
            signals.append(make_signal("shortener_cross_domain", f"줄인 주소({in_host})가 다른 사이트({fin_reg})로 연결됨"))
    hosted = host_matches(fin_host, settings["hosting_platforms"])
    if hosted:
        signals.append(make_signal("hosting_platform", f"누구나 무료로 페이지를 만들 수 있는 주소({fin_host})"))

    # ---- 신뢰 사이트 ----
    trusted = use_whitelist and not hosted and not is_ip(fin_host) and host_matches(fin_host, config.whitelist())
    if trusted:
        signals.append(make_signal("trusted_site", f"널리 알려진 사이트 목록에 있는 주소({fin_reg})"))

    # ---- 도메인 나이 ----
    domain = snap["domain"]
    age = age_days(domain.get("created"), snap["collected_at"])
    if age is not None and age < spec["new_domain"]["max_age_days"]:
        signals.append(make_signal("new_domain", f"사이트가 {max(age, 0)}일 전에 만들어짐 ({fin_reg})"))
    # 오래된 도메인 감점은 11/5 삭제: 해킹당한 오래된 사이트에 피싱 페이지를 올리는 경우가 많아 안전 근거로 보기 어렵다.

    # ---- 브랜드 유사 도메인 (신뢰 사이트는 제외) ----
    if not trusted:
        for host in dict.fromkeys([fin_host, in_host]):
            hit = find_lookalike(host)
            if hit:
                signals.append(make_signal("brand_lookalike", hit["how"]))
                break

    # ======== 수칙 2. 개인정보·금융정보 입력 요구 주의 ========
    # ---- 연결 보안 (단독으로 판정을 바꾸지 않음) ----
    if urlsplit(final_url).scheme == "http":
        signals.append(make_signal("http", "암호로 보호되지 않는 연결이라 입력한 정보가 노출될 수 있음"))
    else:
        cert = snap["cert"]
        if cert.get("valid"):
            signals.append(make_signal("valid_cert", "정상 보안 인증서"))
        elif cert.get("checked"):
            notices.append({"id": "cert_error", "detail": CERT_PROBLEM.get(cert.get("kind"), "인증서 오류")})

    # ---- 페이지 내용 (입력 폼) ----
    if page and page["sensitive_info"]:
        kinds = ", ".join(page["sensitive_info"])
        signals.append(make_signal("sensitive_form", f"{kinds} 입력란이 있음"))
        if not trusted:
            claimed = [b for b in brands_in_text(page["title"]) if not host_matches(fin_host, b["official_domains"])]
            if claimed:
                b = claimed[0]
                signals.append(make_signal("brand_form_mismatch",
                                           f"'{b['name']}'를 내세운 페이지에서 {kinds}를 입력받지만 "
                                           f"공식 주소({b['official_domains'][0]})가 아님"))
    if page and page["external_form_domains"] and not trusted:
        signals.append(make_signal("form_posts_elsewhere",
                                   f"입력한 정보가 다른 사이트({', '.join(page['external_form_domains'][:2])})로 보내짐"))

    # ======== 수칙 3. 앱 설치·파일 다운로드 유도 주의 ========
    # 실행·설치 파일 다운로드는 강한 신호(점수 반영). 악성코드 DB 등재는 점수와 별개로 판정을 '위험'으로 올린다.
    download_name = None
    if trace["is_download"]:
        path = urlsplit(final_url).path
        ext = path.rsplit(".", 1)[-1].lower() if "." in path.rsplit("/", 1)[-1] else ""
        name = "앱 설치 파일(.apk)" if ext in ("apk", "xapk") else (f"실행 파일(.{ext})" if ext else "실행·설치 파일")
        download_name = path.rsplit("/", 1)[-1] or name
        signals.append(make_signal("download", f"{name} 다운로드로 연결됨"))
    if use_db and any(m["threat_type"] != "SOCIAL_ENGINEERING" for m in sb["matches"]):
        notices.append({"id": "malware_db", "escalate": True,
                        "detail": "악성·원치 않는 소프트웨어 배포 사이트로 등록됨 (Google Safe Browsing)"})

    # ======== AI 검사: 고정 항목(사칭 판별) + 자율 영역 (11/27·12/1 팀 결정) ========
    # 모든 입력에 적용한다(링크 직접 입력 포함). 다만 결과가 이미 분명하면 AI를 부르지 않는다(분당 한도 절약).
    # 두 호출은 서로 독립이고 규칙 결과를 받지 않으므로(더블체크) 동시에 실행한다.
    fetched = not trace["error"] and (trace["status"] or 0) < 400
    pre = score(signals)
    ai = {"status": "skipped", "message": "", "result": None, "model": None}
    ai_skip = None
    if not use_ai or not settings["ai"]["enabled"]:
        ai_skip = "AI 분석 꺼짐"
    elif any(s["tier"] == "confirmed" for s in signals):
        ai_skip = "피싱 DB 등재로 AI 분석 생략"
    elif trusted:
        ai_skip = "신뢰 사이트라 AI 분석 생략"
    elif pre["score"] >= settings["ai"]["skip_if_rule_score_at_least"]:
        ai_skip = "규칙 점수만으로 위험이 확실해 AI 분석 생략"
    has_page = bool(page and (page["title"] or page["text"]))

    def cross_task() -> dict:
        try:
            info = readable_notice(context_image_id) if use_ai and not ai_skip and fetched and has_page else None
            return analyze_cross(context_image_id, info, page=page if fetched else None,
                                 final_domain=fin_host, use_ai=use_ai, skip=ai_skip, wait=ai_wait,
                                 url=final_url if ai_url_cache else None)
        except Exception as e:  # noqa: BLE001 - 자율 영역이 실패해도 나머지 분석은 계속
            return {"status": "error", "message": f"자율 영역 검사 실패 ({type(e).__name__})", "findings": [],
                    "dropped": 0, "lowered": 0, "with_notice": False, "max_points": 0, "signal": None}
    cross_job = _ai_pool.submit(cross_task)

    if ai_skip:
        ai["message"] = ai_skip
    elif not has_page:
        ai["message"] = "분석할 페이지 내용이 없음" + (f" (접속 결과: {trace['error'] or 'HTTP ' + str(trace['status'])})"
                                                   if trace["error"] or (trace["status"] or 0) >= 400 else "")
    else:
        res = ai_judge.judge_page(page, fin_host, wait=ai_wait, url=final_url if ai_url_cache else None)
        ai.update(status=res["status"], model=res["model"])
        if res["status"] == "ok":
            ai["result"] = res["result"]
            sig, ai["message"] = ai_signal(res["result"], fin_host)
            # 공식 주소 대조를 면제할 '회사가 따로 쓰는 진짜 주소' 조건: 입력받는 정보가 전혀 없고, 오래된 자체 도메인
            no_input = not (page["requested_info"] or page["forms"] or res["result"].get("requested_info"))
            own_site = (no_input and age is not None and age >= settings["ai"].get("official_exempt_min_age_days", 365)
                        and not hosted and not is_ip(fin_host) and not any(s["id"] == "brand_lookalike" for s in signals))
            if sig:
                signals.append(sig)
            official_sig = official_mismatch_signal(res["result"], fin_host, sig, own_site)  # 공식 주소 대조(킬 스위치)
            if official_sig:
                signals.append(official_sig)
        else:
            ai["message"] = res["error"]
    cross = cross_job.result()
    if cross["signal"]:
        signals.append(cross["signal"])

    # ======== 맥락 비교 — QR 안내문과 페이지 목적 (복합 QR에만 적용) ========
    # 안내문(Gemini 멀티모달로 읽음)과 접속 페이지의 목적이 맞는지 Jev로 판정. 사진이 없거나(링크 직접 입력) 단순 QR이면 건너뜀.
    # 접속 실패(오류·HTTP 400 이상)면 오류 화면을 '페이지 목적'으로 오해하지 않도록 비교하지 않는다.
    # 강한 불일치(ai_context_mismatch)는 킬 스위치: 점수와 상관없이 '위험'.
    context = analyze_context(context_image_id, page=page if fetched else None,
                              ai_result=ai["result"] if fetched else None, download_name=download_name,
                              fetch_note=trace["error"] or f"HTTP {trace['status']}")
    signals.extend(context["signals"])

    # ---- 최종 판정 ----
    # 피싱 판정과 기타 위협은 따로 계산하고 따로 표시한다.
    # 악성코드 DB 등재만 종합 판정을 '위험'으로 올리되, 화면 문구는 '피싱'이 아니라 '악성코드'로 안내한다.
    final = score(signals)
    phishing_verdict = final["verdict"]
    malware = any(n.get("escalate") for n in notices)
    verdict = "danger" if malware else phishing_verdict
    risk_reasons = [r for r in final["risk_reasons"] if r["tier"] != "fact"]

    # 검사 항목별 결과를 매길 때, 검사 자체를 못 한 항목은 '안전'이 아니라 '해당 없음/확인 불가'로 표시한다.
    is_http = urlsplit(final_url).scheme == "http"
    unavailable = {
        "db": None if use_db and (sb["checked"] or snap["phish_feed"]["checked"]) else
              ("DB 조회 끔" if not use_db else "DB 조회 실패"),
        "domain_age": None if age is not None else "사이트가 만들어진 시기를 확인할 수 없음",
        "shortener": None if host_matches(in_host, settings["shorteners"]) else "줄인 주소가 아님",
        "ai": None if ai["status"] == "ok" else ai["message"] or "AI 분석 안 함",
        "page": None if page else "페이지 내용 없음",
        "cert": "암호 보호가 없는 연결이라 인증서가 없음" if is_http else (None if snap["cert"].get("checked") else "인증서 확인 불가"),
        "whitelist": None if use_whitelist else "신뢰 목록 끔",
        "context": None if context["status"] == "ok" else context["message"],
        # 안내문 읽기에 실패하면 읽기 실패 사유(notice_status)를 쓴다. message 는 Jev 사진 직접 판정의 결과 문구로
        # 바뀌어 있을 수 있어, 그대로 쓰면 '안내문을 읽지 못했어요 (목적이 다름…)' 같은 엉뚱한 문장이 된다.
        "notice": None if context["notice"] else (context.get("notice_status") or context["message"] or "안내문 사진 없음"),
        "cross_check": cross["message"] if cross["status"] != "ok" else None,
    }
    # 위 항목 중 '하려 했지만 실패한' 것 → 화면에 '확인 불가'(나머지는 '해당 없음')
    failed = {k for k, bad in {
        "db": use_db and unavailable["db"] is not None,
        "domain_age": age is None,
        "ai": ai["status"] not in ("ok", "skipped") or (ai["status"] == "skipped" and not fetched and use_ai),
        "page": page is None and not fetched,
        "cert": not is_http and not snap["cert"].get("checked"),
        "context": context["status"] == "error",
        "notice": bool(context.get("notice_status")),
        "cross_check": cross["status"] == "error" or (cross["status"] == "skipped" and not fetched and use_ai
                                                      and not ai_skip),
    }.items() if bad and unavailable.get(k)}
    # 단순 QR(QR이 화면 대부분을 채운 사진)은 안내문이 없으므로 안내문 관련 검사 결과를 비워 둔다('-').
    # AI 검사 자율 영역(cross_check)은 안내문이 없어도 페이지를 검사하므로 비우지 않는다.
    blank = {"context", "notice"} if context["status"] == "qr_only" else set()
    rules = hierarchy.build(verdict=verdict, phishing_verdict=phishing_verdict, risk_reasons=risk_reasons,
                            safe_reasons=final["safe_reasons"], notices=notices, unavailable=unavailable,
                            failed=failed, blank=blank)
    th = final["breakdown"]["thresholds"]
    level = safe_level(final["score"], th) if phishing_verdict == "safe" else None
    action, one_liner = rules["action"], rules["one_liner"]
    if verdict == "safe" and not rules["top_rule"]:
        one_liner, action = SAFE_LEVELS[level]["one_liner"], SAFE_LEVELS[level]["action"]
    head = headline(phishing_verdict, malware, len(notices),
                    download=any(r["id"] == "download" for r in risk_reasons), level=level or "none")
    # 결과 카드는 두 칸만: 단어 요약(위협 종류 + 등급) / 한 줄 설명(근거 + 할 일)
    summary = SAFE_LEVELS[level]["label"] if verdict == "safe" else f"{head['kind']} {VERDICT_LABEL[verdict]}"
    card_line = " ".join(x for x in (one_liner, action) if x)
    failures = failure_messages(failed, unavailable, trace, fetched)

    return {
        "input_url": input_url,
        "final_url": final_url,
        "redirects": trace["chain"],
        "verdict": verdict,
        "verdict_label": SAFE_LEVELS[level]["label"] if verdict == "safe" else VERDICT_LABEL[verdict],
        "safe_level": level,  # 안전 판정일 때 화면 문구 단계: none / minor / check
        "phishing_verdict": phishing_verdict,
        "phishing_verdict_label": VERDICT_LABEL[phishing_verdict],
        "headline": head,
        "summary": summary,
        "card_line": card_line,
        # 하려 했지만 실패한 검사의 사유를 사람이 읽는 문장으로 (결과 카드에 표시). 없으면 빈 목록
        "failures": failures,
        "score": final["score"],
        # 킬 스위치가 걸렸으면 점수와 관계없이 '위험'. 점수는 그대로 보여 주고, 화면이 이 사유를 따로 크게 안내한다.
        "kill_switches": kill_switches(risk_reasons, notices),
        # 화면 표시용 위험도. 점수는 scoring.json 의 max_score(100점)에서 이미 잘려 있다.
        "risk_display": {"value": min(final["score"], 100), "max": 100,
                         "caution": th["caution"], "danger": th["danger"]},
        "breakdown": final["breakdown"],
        # 판정 위계: 범죄유형, 대표 예방 수칙 한 줄, 행동 안내, 대분류>중분류>검사 항목 트리 리포트
        "crime_type": rules["crime_type"],
        "top_rule": rules["top_rule"],
        "one_liner": one_liner,
        "action": action,
        "report": rules["report"],
        "risk_reasons": risk_reasons,
        "safe_reasons": final["safe_reasons"],
        "notices": notices,
        "ai": ai,
        "context": context,
        "cross_check": cross,
        # 더블체크 비교: 규칙과 AI가 같은 결론인지 (both / rule_only / ai_only / none / not_run)
        "ai_agreement": agreement(signals, ai["status"] == "ok" or cross["status"] == "ok" or context["status"] == "ok"),
        "page": {"title": page["title"], "requested_info": page["requested_info"]} if page else None,
        "checks": {
            "fetch": trace["error"] or f"HTTP {trace['status']}",
            "domain_created": domain.get("created") if domain.get("checked") else f"확인 불가 ({domain.get('error')})",
            "domain_age_days": age,
            "cert": "해당 없음(http)" if urlsplit(final_url).scheme == "http" else (
                "정상" if snap["cert"].get("valid") else (snap["cert"].get("error") or "확인 불가")),
            "safe_browsing": ("등재: " + ", ".join(m["threat_type"] for m in sb["matches"]) if sb["matches"]
                              else "미등재") if sb["checked"] else f"확인 불가 ({sb['error']})",
            "phish_feed": ("등재" if snap["phish_feed"]["matches"] else "미등재") if snap["phish_feed"]["checked"]
            else f"확인 불가 ({snap['phish_feed']['error']})",
        },
        "screenshot": None,
    }
