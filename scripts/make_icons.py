r"""앱 아이콘 만들기: 원본 그림 한 장(static/icons/src/owleye_icon.png)에서 크기별 아이콘 4개를 만든다.

실행:  .\.venv\Scripts\python scripts\make_icons.py
아이콘 그림을 바꾸려면 원본 파일만 교체하고 다시 실행한다. (Pillow 필요: requirements-dev.txt)

원본은 흰 바탕 위에 둥근 사각형 타일이 그려진 그림이다.
- icon-192 / icon-512: 타일만 잘라 내고 바깥(흰 바탕)은 투명하게
- icon-maskable-512: 기기가 원·둥근 사각형으로 잘라 쓰는 아이콘. 바탕을 타일 색으로 가득 채우고 그림은 조금 줄여 가운데에
- apple-touch-icon(180): 아이폰은 투명을 검게 칠하므로 바탕을 가득 채운 그림 사용
"""
from pathlib import Path
from PIL import Image, ImageChops, ImageDraw, ImageFilter

ICONS = Path(__file__).resolve().parent.parent / "static" / "icons"
SRC = ICONS / "src" / "owleye_icon.png"
MARK = (255, 0, 255)


def load_tile():
    """원본에서 타일 부분만 정사각형으로 잘라 (그림, 타일 영역 표시)를 돌려준다."""
    src = Image.open(SRC).convert("RGB")
    w, h = src.size
    work = src.copy()
    for corner in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):   # 네 모서리에서 이어진 흰 바탕을 찾는다
        ImageDraw.floodfill(work, corner, MARK, thresh=60)
    outside = ImageChops.difference(work, Image.new("RGB", work.size, MARK)).convert("L").point(lambda v: 0 if v == 0 else 255)
    mask = outside.filter(ImageFilter.MinFilter(7)).filter(ImageFilter.GaussianBlur(1.2))   # 가장자리 흰 테를 없애려고 살짝 안쪽으로
    l, t, r, b = outside.getbbox()
    side = max(r - l, b - t)
    cx, cy = (l + r) // 2, (t + b) // 2
    box = (cx - side // 2, cy - side // 2, cx - side // 2 + side, cy - side // 2 + side)
    return src.crop(box), mask.crop(box)


def full_bleed(tile, mask, scale):
    """바탕을 타일 색(네 귀퉁이 색을 이어 붙인 그러데이션)으로 채우고 그 위에 타일을 scale 배로 올린다."""
    n = tile.size[0]
    inset = int(n * 0.07)
    pts = [(inset, inset), (n - inset, inset), (inset, n - inset), (n - inset, n - inset)]
    corners = Image.new("RGB", (2, 2))
    corners.putdata([tile.getpixel(p) for p in pts])
    bg = corners.resize((n, n), Image.BILINEAR)
    m = int(n * scale)
    off = (n - m) // 2
    bg.paste(tile.resize((m, m), Image.LANCZOS), (off, off), mask.resize((m, m), Image.LANCZOS))
    return bg


def main():
    tile, mask = load_tile()
    cut = tile.convert("RGBA")
    cut.putalpha(mask)
    cut.resize((512, 512), Image.LANCZOS).save(ICONS / "icon-512.png")
    cut.resize((192, 192), Image.LANCZOS).save(ICONS / "icon-192.png")
    full_bleed(tile, mask, 0.90).resize((512, 512), Image.LANCZOS).save(ICONS / "icon-maskable-512.png")
    full_bleed(tile, mask, 1.0).resize((180, 180), Image.LANCZOS).save(ICONS / "apple-touch-icon.png")
    print("아이콘 4개를 만들었습니다:", ICONS)


if __name__ == "__main__":
    main()
