"""이미지에서 QR 코드를 모두 찾아 내용을 읽는다.

- 주 인식기: zxing-cpp (QR·바코드 인식 전용 라이브러리). 포스터 사진 속 작은 QR도 잘 읽고 빠르다.
- 보조 인식기: OpenCV. zxing-cpp 가 하나도 못 찾았을 때만 쓴다.
"""
import cv2
import numpy as np
import zxingcpp

_UPSCALE_MAX_SIDE = 4200  # 이보다 큰 사진은 2배 확대 재시도를 하지 않는다 (메모리·시간)


def _zxing(img) -> list:
    """zxing-cpp 로 QR을 찾는다. 못 찾으면 2배로 키워 한 번 더 찾는다(작거나 흐린 QR). 결과: (인식 결과 목록, 확대 배율)"""
    try:
        res = zxingcpp.read_barcodes(img, formats=zxingcpp.BarcodeFormat.QRCode)
    except Exception:  # 인식기 오류가 나도 보조 인식기로 넘어가게 한다
        res = []
    if res or max(img.shape[:2]) > _UPSCALE_MAX_SIDE:
        return res, 1.0
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    big = cv2.resize(gray, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    try:
        return zxingcpp.read_barcodes(big, formats=zxingcpp.BarcodeFormat.QRCode), 2.0
    except Exception:
        return [], 1.0


def _opencv_decode(img) -> list[str]:
    found: list[str] = []
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    candidates = [img, gray]
    h, w = gray.shape
    if max(h, w) < 800:  # 작은 이미지는 키워서 다시 시도
        candidates.append(cv2.resize(gray, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC))
    elif max(h, w) > 2000:  # 너무 큰 사진은 줄여서 다시 시도
        scale = 1600 / max(h, w)
        candidates.append(cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA))

    detectors = [cv2.QRCodeDetector()]
    if hasattr(cv2, "QRCodeDetectorAruco"):
        detectors.append(cv2.QRCodeDetectorAruco())
    for det in detectors:
        for cand in candidates:
            try:
                ok, texts, _, _ = det.detectAndDecodeMulti(cand)
                if ok:
                    found += [t for t in texts if t and t not in found]
            except cv2.error:
                pass
            if not found:
                try:
                    text, _, _ = det.detectAndDecode(cand)
                    if text:
                        found.append(text)
                except cv2.error:
                    pass
    return found


def decode_image(data: bytes) -> list[str]:
    """사진 속 QR 내용을 모두 돌려준다. (같은 내용은 한 번만, 사진에서 큰 QR부터)"""
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("이미지 파일을 읽을 수 없습니다.")
    results, _ = _zxing(img)
    found: list[str] = []
    for r in sorted(results, key=_area, reverse=True):
        if r.text and r.text not in found:
            found.append(r.text)
    return found or _opencv_decode(img)


def _area(result) -> float:
    """인식된 QR의 네 꼭짓점으로 넓이(px²)를 구한다."""
    p = result.position
    quad = np.float32([[c.x, c.y] for c in (p.top_left, p.top_right, p.bottom_right, p.bottom_left)])
    return abs(cv2.contourArea(quad))


def qr_area_ratio(img) -> float | None:
    """사진에서 QR코드가 차지하는 면적 비율(0~1). QR을 못 찾으면 None.

    맥락 분석 생략 판단용: QR만 가까이 찍은 사진은 비율이 크고, 안내문과 함께 찍은 사진은 작다.
    QR이 여러 개면 가장 큰 것 기준.
    """
    if img is None:
        return None
    results, scale = _zxing(img)
    if results:
        h, w = img.shape[:2]
        ratio = max(_area(r) for r in results) / float(h * w * scale * scale)
        if ratio > 0:
            return round(min(ratio, 1.0), 4)
    return _opencv_ratio(img)


def _opencv_ratio(img) -> float | None:
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    h, w = gray.shape
    if max(h, w) > 1600:  # 큰 사진은 줄여서 찾는다 (속도). 비율이라 줄여도 값은 같다.
        scale = 1600 / max(h, w)
        gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        h, w = gray.shape
    best = None
    for det in [cv2.QRCodeDetector()] + ([cv2.QRCodeDetectorAruco()] if hasattr(cv2, "QRCodeDetectorAruco") else []):
        try:
            ok, points = det.detectMulti(gray)
        except cv2.error:
            ok, points = False, None
        if not ok or points is None:
            try:
                ok, points = det.detect(gray)
                points = None if not ok or points is None else points.reshape(1, 4, 2)
            except cv2.error:
                points = None
        if points is None:
            continue
        for quad in points:
            area = abs(cv2.contourArea(quad.reshape(4, 2).astype(np.float32)))
            ratio = area / float(h * w)
            if ratio > 0 and (best is None or ratio > best):
                best = ratio
        if best is not None:
            break
    return None if best is None else round(min(best, 1.0), 4)
