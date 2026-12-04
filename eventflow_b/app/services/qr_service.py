"""QR-картинки: PNG и SVG из токена (segno, без Pillow).

Токен короткий (`12.abcd...`), поэтому QR получается компактным и читается
телефоном с экрана. Отдаём байты — фронт показывает их в <img src="...">.
"""

import io

import segno

# Контрастный «проекторный» стиль: тёмно-синие модули на белом.
_DARK = "#0f172a"
_LIGHT = "#ffffff"

_SVG_NS = 'xmlns="http://www.w3.org/2000/svg"'


def _with_namespace(svg: str) -> str:
    """Добавить xmlns, если segno его не поставил.

    svg_inline() рассчитан на вставку прямо в HTML (там xmlns необязателен),
    но мы отдаём файл по URL и показываем в <img>: без xmlns браузер считает
    документ «чужим» и рисует пустой (белый) экран.
    """
    if "xmlns=" in svg[:400]:
        return svg
    return svg.replace("<svg ", f"<svg {_SVG_NS} ", 1)


def qr_png(data: str, scale: int = 8, border: int = 2) -> bytes:
    """QR как PNG-байты (для кнопки «Показать QR» и сохранения картинкой)."""
    qr = segno.make(data, error="m")
    buf = io.BytesIO()
    qr.save(buf, kind="png", scale=max(2, min(scale, 20)), border=max(0, min(border, 8)), dark=_DARK, light=_LIGHT)
    return buf.getvalue()


def qr_svg(data: str, scale: int = 6, border: int = 2) -> str:
    """QR как SVG-строка (чёткий на любом экране, годится и для <img>, и для inline)."""
    qr = segno.make(data, error="m")
    svg = qr.svg_inline(scale=max(2, min(scale, 20)), border=max(0, min(border, 8)), dark=_DARK, light=_LIGHT)
    return _with_namespace(svg)


def qr_data_uri(data: str, scale: int = 6) -> str:
    """data:image/svg+xml — если фронту удобнее вставить без отдельного запроса."""
    import base64

    svg = qr_svg(data, scale=scale)
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()