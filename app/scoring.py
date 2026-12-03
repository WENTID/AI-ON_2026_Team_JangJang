"""피싱 점수 계산 (요구사항 4-1 ~ 4-4).

- 확정 신호(킬 스위치): 점수와 상관없이 '위험' (피싱 DB 등재, 안내문과 페이지 목적 강한 불일치)
- 강한 신호: 높은 배점
- 약한 신호: 낮은 배점, 합계 상한(weak_cap). 약한 신호만으로는 최대 '경고'
- 안전 신호: 감점. 확정 신호는 상쇄하지 못함
- 조합 규칙: 함께 나타나면 위험한 신호 조합에 추가 점수
- 중복 묶음(overlaps): 같은 사실을 규칙·AI가 함께 잡으면 점수가 큰 하나만 반영
- AI 상한(ai_cap): AI 판단 신호(ai_signals)의 합계는 ai_cap 점까지만 반영. AI는 보조 도구라 단독으로는 최대 '경고'
  (안전 신호 감점을 뺀 뒤에 상한을 적용한다. AI 단독으로 상한을 넘게 잡았으면 감점이 있어도 '경고'가 유지된다)
- 총점은 max_score(100점)에서 자른다
배점·임계값·조합 규칙은 모두 config/scoring.json 에서 읽는다.
"""
from . import config

VERDICT_LABEL = {"safe": "안전", "caution": "경고", "danger": "위험"}


def make_signal(signal_id: str, detail: str, source: str = "규칙") -> dict:
    spec = config.scoring()["signals"][signal_id]
    return {"id": signal_id, "tier": spec["tier"], "points": spec["points"],
            "label": spec["label"], "detail": detail, "source": source}


def score(signals: list[dict]) -> dict:
    cfg = config.scoring()
    present = {s["id"] for s in signals}
    signals = list(signals)
    for combo in cfg["combos"]:
        if all(cond in present for cond in combo["when"]):
            signals.append({"id": combo["id"], "tier": combo["tier"], "points": combo["points"],
                            "label": combo["label"], "detail": combo["detail"], "source": "조합 규칙"})

    # 중복 묶음: 함께 걸린 신호 중 점수가 가장 큰 것(같으면 앞에 적힌 것)만 남기고 나머지는 0점 처리
    for group in cfg.get("overlaps", []):
        hits = [s for s in signals if s["id"] in group["signals"]]
        if len(hits) < 2:
            continue
        keep = max(hits, key=lambda s: (s["points"], -group["signals"].index(s["id"])))
        signals = [s if s is keep or s not in hits else
                   {**s, "points": 0, "detail": f"{s['detail']} ({group['note']})"} for s in signals]

    by_tier = {t: [s for s in signals if s["tier"] == t] for t in ("confirmed", "strong", "weak", "safe")}
    # AI 판단 신호는 따로 모아 ai_cap 까지만 반영한다. 규칙 신호는 기존 방식 그대로(강한 신호 합산, 약한 신호는 weak_cap).
    ai_ids = set(cfg.get("ai_signals", []))
    is_ai = lambda s: s["id"] in ai_ids  # noqa: E731
    strong = sum(s["points"] for s in by_tier["strong"] if not is_ai(s))
    weak_raw = sum(s["points"] for s in by_tier["weak"] if not is_ai(s))
    weak = min(weak_raw, cfg["weak_cap"])
    ai_raw = sum(s["points"] for s in by_tier["strong"] + by_tier["weak"] if is_ai(s))
    safe = sum(s["points"] for s in by_tier["safe"])
    # 안전 신호 감점은 규칙 점수에서 먼저 빼고, 남은 감점만 AI 합계에서 뺀 뒤 ai_cap 을 적용한다.
    # (상한을 먼저 적용하고 감점을 빼면 AI 단독 30점 - 인증서 5점 = 25점 '안전'이 되어, 'AI 단독은 최대 경고'가 지켜지지 않는다)
    rule = strong + weak
    ai = min(max(0, ai_raw - max(0, safe - rule)), cfg.get("ai_cap", ai_raw))
    total = min(max(0, rule - safe) + ai, cfg.get("max_score", 100))

    th = cfg["thresholds"]
    if by_tier["confirmed"]:
        verdict = "danger"
    elif total >= th["danger"]:
        verdict = "danger"
    elif total >= th["caution"]:
        verdict = "caution"
    else:
        verdict = "safe"
    if verdict == "danger" and not by_tier["strong"] and not by_tier["confirmed"]:
        verdict = "caution"  # 약한 신호만으로는 최대 '경고'

    # 영향이 큰 순서: 확정 > 강한(점수 큰 순) > 약한(점수 큰 순)
    risk = by_tier["confirmed"] + sorted(by_tier["strong"], key=lambda s: -s["points"]) \
        + sorted(by_tier["weak"], key=lambda s: -s["points"])
    return {
        "verdict": verdict,
        "score": total,
        "breakdown": {"strong": strong, "weak": weak, "weak_raw": weak_raw, "weak_cap": cfg["weak_cap"],
                      "ai": ai, "ai_raw": ai_raw, "ai_cap": cfg.get("ai_cap"),
                      "safe": safe, "thresholds": th},
        "risk_reasons": risk,
        "safe_reasons": sorted(by_tier["safe"], key=lambda s: -s["points"]),
    }
