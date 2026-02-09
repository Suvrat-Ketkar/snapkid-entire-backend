import sys
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib.units import mm

IN_PATH = r"c:\Users\hp\OneDrive\Desktop\x44_backend\snapkid-backend\analysis_emotion_metrics_explained.txt"
OUT_PATH = r"c:\Users\hp\Downloads\analysis_emotion_metrics_explained.pdf"

PAGE_WIDTH, PAGE_HEIGHT = A4
MARGIN_LEFT = 20 * mm
MARGIN_RIGHT = 20 * mm
MARGIN_TOP = 20 * mm
MARGIN_BOTTOM = 20 * mm
LINE_HEIGHT = 11  # points
FONT_NAME = 'Helvetica'
FONT_SIZE = 10

def wrap_text(text, max_chars):
    words = text.split()
    lines = []
    cur = ''
    for w in words:
        if len(cur) + 1 + len(w) <= max_chars:
            cur = (cur + ' ' + w).strip()
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def main():
    try:
        with open(IN_PATH, 'r', encoding='utf-8') as f:
            lines = f.readlines()
    except Exception as e:
        print(f"Failed to open input file: {e}")
        sys.exit(2)

    c = canvas.Canvas(OUT_PATH, pagesize=A4)
    c.setFont(FONT_NAME, FONT_SIZE)

    usable_width = PAGE_WIDTH - MARGIN_LEFT - MARGIN_RIGHT
    # approximate max chars per line for wrapping
    max_chars = int((usable_width / (FONT_SIZE * 0.6)))

    x = MARGIN_LEFT
    y = PAGE_HEIGHT - MARGIN_TOP

    for raw in lines:
        raw = raw.rstrip('\n')
        if raw.strip() == '':
            y -= LINE_HEIGHT  # blank line
            if y < MARGIN_BOTTOM:
                c.showPage()
                c.setFont(FONT_NAME, FONT_SIZE)
                y = PAGE_HEIGHT - MARGIN_TOP
            continue

        wrapped = wrap_text(raw, max_chars)
        for wline in wrapped:
            if y < MARGIN_BOTTOM + LINE_HEIGHT:
                c.showPage()
                c.setFont(FONT_NAME, FONT_SIZE)
                y = PAGE_HEIGHT - MARGIN_TOP
            c.drawString(x, y, wline)
            y -= LINE_HEIGHT

    c.save()
    print(f"Wrote PDF to: {OUT_PATH}")

if __name__ == '__main__':
    main()
