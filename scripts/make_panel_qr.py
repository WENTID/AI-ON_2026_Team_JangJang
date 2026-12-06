r"""발표 판넬에 넣을 서비스 주소 QR 만들기.

실행:  .\.venv\Scripts\python scripts\make_panel_qr.py [주소]
결과:  docs/panel/owleye_qr.png (인쇄용 큰 그림), docs/panel/owleye_qr.svg (확대해도 안 깨지는 그림)

- 새 라이브러리 없이, 이미 쓰고 있는 zxing-cpp(QR 읽기용)의 만들기 기능을 쓴다.
- 오류 복원 수준 H(가장 높음): 인쇄물이 일부 가려지거나 구겨져도 읽힌다.
- 만든 뒤 두 가지 판독기(zxing-cpp, OpenCV)로 다시 읽어 주소가 맞는지 확인한다.
"""
import sys
from pathlib import Path

import cv2
import numpy as np
import zxingcpp

DEFAULT_URL = "https://owleye.onrender.com/"
OUT_DIR = Path(__file__).resolve().parent.parent / "docs" / "panel"
SCALE = 40  # QR 한 칸을 40픽셀로 → 약 1500픽셀짜리 그림


def main() -> int:
    url = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_URL
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    png_path = OUT_DIR / "owleye_qr.png"
    svg_path = OUT_DIR / "owleye_qr.svg"

    code = zxingcpp.create_barcode(url, zxingcpp.BarcodeFormat.QRCode, ec_level="H")
    img = np.array(zxingcpp.write_barcode_to_image(code, scale=SCALE))
    # 한글 경로에서도 저장되도록 imencode 후 직접 쓴다
    png_path.write_bytes(cv2.imencode(".png", img)[1].tobytes())
    svg_path.write_text(zxingcpp.write_barcode_to_svg(code, scale=SCALE), encoding="utf-8")

    # 검증: 저장한 파일을 다시 읽어서 판독
    saved = cv2.imdecode(np.frombuffer(png_path.read_bytes(), np.uint8), cv2.IMREAD_GRAYSCALE)
    small = cv2.GaussianBlur(cv2.resize(saved, (160, 160), interpolation=cv2.INTER_AREA), (3, 3), 0)
    checks = {
        "zxing-cpp (원본)": [r.text for r in zxingcpp.read_barcodes(saved)],
        # OpenCV 기본 판독기는 1500픽셀이 넘는 깨끗한 그림에서 QR 위치를 못 찾는 버릇이 있어
        # (그림 문제가 아님), 원본은 다른 방식(Aruco) 판독기로, 기본 판독기는 절반 크기로 확인한다.
        "OpenCV Aruco 방식 (원본)": [cv2.QRCodeDetectorAruco().detectAndDecode(saved)[0]],
        "OpenCV 기본 방식 (절반 크기)": [cv2.QRCodeDetector().detectAndDecode(
            cv2.resize(saved, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA))[0]],
        "zxing-cpp (작게 줄이고 흐리게)": [r.text for r in zxingcpp.read_barcodes(small)],
    }
    ok = True
    for name, texts in checks.items():
        good = texts == [url]
        ok = ok and good
        print(f"  {'통과' if good else '실패'}  {name}: {texts}")
    print(f"주소: {url}")
    print(f"크기: {saved.shape[1]}x{saved.shape[0]}픽셀, 오류 복원 수준: {code.ec_level}")
    print(f"저장: {png_path}\n      {svg_path}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
