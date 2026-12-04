"""Эмодзи-каталог на основе ОФИЦИАЛЬНОГО набора GitHub (gemoji).

Репозиторий github/gemoji скопирован в static/vendor/gemoji; данные —
`db/emoji.json` (он и задаёт коды и символы: `fire` ↔ 🔥, `:fire:`). Так каталог
ровно совпадает с GitHub: те же shortcode, символы, категории и теги.

Для пикера каталог отдаёт сам эмодзи-символ (`char`), а `svg_url` — опциональную
анимированную картинку. Анимация — SMIL внутри SVG, генерируется локально
(без внешних CDN), файлы кэшируются в static/emoji/inline/.
"""

import io
import json
import zipfile
from pathlib import Path

# Приоритетные эмодзи — в начало пикера (пользователь просил эти).
PREFERRED = [
    "alien-monster", "alien", "eyes", "grinning", "grin", "heart-eyes",
    "kissing-heart", "smiling-hearts", "money-mouth-face", "loudspeaker",
    "musical-note", "musical-notes", "microphone", "heart", "sparkles",
    "tada", "fire", "rocket", "heavy-check-mark", "clap", "trophy",
    "calendar", "round-pushpin", "star", "zap", "wave", "thinking-face",
    "ok-hand", "coffee", "pizza",
]

_VENDOR_DB = Path(__file__).resolve().parent.parent.parent / "static" / "vendor" / "gemoji" / "db" / "emoji.json"
_INLINE_DIR = Path(__file__).resolve().parent.parent.parent / "static" / "emoji" / "inline"
_STATIC_DIR = Path(__file__).resolve().parent.parent.parent / "static" / "emoji"
# Материализованные SVG из static/emoji: их можно отдавать напрямую, без API.
_STATIC_CODES = {p.stem for p in _STATIC_DIR.glob("*.svg")} if _STATIC_DIR.is_dir() else set()

# Анимированные PNG Microsoft Fluent (собираются scripts/build_fluent_emoji.py).
_FLUENT_DIR = Path(__file__).resolve().parent.parent.parent / "static" / "vendor" / "fluent"
_FLUENT_MANIFEST = _FLUENT_DIR / "manifest.json"


def _load_fluent() -> dict[str, dict]:
    """{код эмодзи → запись манифеста} — пусто, если библиотека ещё не собрана."""
    if not _FLUENT_MANIFEST.is_file():
        return {}
    try:
        data = json.loads(_FLUENT_MANIFEST.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {item["code"]: item for item in data.get("emoji", []) if item.get("file")}


FLUENT: dict[str, dict] = _load_fluent()


def animated_url(code: str) -> str | None:
    """Ссылка на анимированный PNG Fluent для кода эмодзи (или None)."""
    item = FLUENT.get(code)
    return f"/static/vendor/fluent/{item['file']}" if item else None


# Кэш каталога и карты «символ → анимация». Оба результата статичны между
# запусками; объявлены ДО функций, которые их используют (иначе Python
# считает имя локальной переменной из-за присваивания внутри функции).
_ANIMATED_MAP_CACHE: dict[str, str] = {}
_CATALOG_CACHE: list[dict] | None = None


def animated_map() -> dict[str, str]:
    """Соответствие «символ эмодзи → анимированный URL» для ВСЕХ символов,
    у которых в /static/vendor/fluent есть файл.

    Фронт грузит эту карту один раз и сразу заменяет в тексте любой юникод-
    эмодзи (😍, 🔥, ✅ …) на анимированную картинку, без встроенного набора.
    Результат кэшируется: карта не меняется между запросами, а собирать её
    каждый раз — тысячи лишних итераций на каждый запрос фронта.
    """
    if _ANIMATED_MAP_CACHE:
        return dict(_ANIMATED_MAP_CACHE)
    out: dict[str, str] = {}
    for char, item in BY_CHAR.items():
        url = animated_url(item["code"])
        if url:
            out[char] = url
    _ANIMATED_MAP_CACHE.update(out)
    return dict(out)


_ANIMATIONS = {
    "bounce": '<animateTransform attributeName="transform" type="translate" values="0 0; 0 -5; 0 0" dur="1s" repeatCount="indefinite"/>',
    "float": '<animateTransform attributeName="transform" type="translate" values="0 0; 0 -2.5; 0 0" dur="2.2s" repeatCount="indefinite"/>',
    "pulse": '<animateTransform attributeName="transform" type="scale" values="1; 1.12; 1" dur="1.1s" repeatCount="indefinite"/>',
    "wiggle": '<animateTransform attributeName="transform" type="rotate" values="-9; 9; -9" dur="0.9s" repeatCount="indefinite"/>',
    "spin": '<animateTransform attributeName="transform" type="rotate" from="0" to="360" dur="2.6s" repeatCount="indefinite"/>',
}


def _load() -> list[dict]:
    """Сырые записи gemoji, обогащённые анимацией и флагом «избранное»."""
    with open(_VENDOR_DB, encoding="utf-8") as f:
        raw = json.load(f)
    used: dict[str, int] = {}

    def animation_for(code: str) -> str:
        names = list(_ANIMATIONS.keys())
        used[code] = used.get(code, 0)
        idx = (used[code] + hash(code)) % len(names)
        used[code] += 1
        return names[idx]

    items = []
    for e in raw:
        char = e["emoji"] or ""
        code = (e.get("aliases") or [None])[0]
        if not code or not char:
            continue
        items.append(
            {
                "code": code,
                "char": char,
                "name": e.get("description") or code,
                "category": e.get("category") or "Other",
                "tags": e.get("tags") or [],
                "aliases": e.get("aliases") or [],
                "animation": animation_for(code),
                "featured": code in PREFERRED,
            }
        )
    return items


EMOJI: list[dict] = _load()
BY_CODE: dict[str, dict] = {e["code"]: e for e in EMOJI}
BY_CHAR: dict[str, dict] = {}
for _e in EMOJI:
    BY_CHAR[_e["char"]] = _e
    BY_CHAR.setdefault(_e["char"].replace("\ufe0f", ""), _e)

# категории в фиксированном порядке (порядок gemoji, без «Other» первым)
_CATEGORY_ORDER = [
    "Smileys & Emotion", "People & Body", "Animals & Nature", "Food & Drink",
    "Travel & Places", "Activities", "Objects", "Symbols", "Flags",
]


def static_url(code: str) -> str | None:
    """URL готового SVG из static/emoji (None для не-избранных emoji)."""
    return f"/static/emoji/{code}.svg" if code in _STATIC_CODES else None


def catalog() -> list[dict]:
    """Список для пикера: символ, код, имя, категория и ссылки на картинку.

    `animated_url` — анимированный PNG Fluent (основной вариант), `svg_url` и
    `static_url` — прежние сгенерированные SVG, оставлены как запасные.
    Результат кэшируется: каталог статичен между запусками, а собирать его
    на каждый запрос /api/v1/emoji — тысячи итераций сортировки и dict'ов.
    """
    global _CATALOG_CACHE
    if _CATALOG_CACHE is not None:
        return list(_CATALOG_CACHE)
    cat_order = {c: i for i, c in enumerate(_CATEGORY_ORDER)}
    items = [e for e in EMOJI if e["featured"]] + [e for e in EMOJI if not e["featured"]]
    items.sort(
        key=lambda e: (
            0 if e["featured"] else 1,
            cat_order.get(e["category"], 99),
            e["code"],
        )
    )
    result = [
        {
            "code": e["code"],
            "char": e["char"],
            "name": e["name"],
            "category": e["category"],
            "tags": e["tags"],
            "featured": e["featured"],
            "animation": e["animation"],
            "github_style": f":{e['code']}:",
            "animated_url": animated_url(e["code"]),
            "svg_url": f"/api/v1/emoji/{e['code']}.svg",
            "static_url": static_url(e["code"]),
        }
        for e in items
    ]
    _CATALOG_CACHE = result
    return list(result)


def resolve(user_value: str) -> dict | None:
    """По коду (`:fire:`), коду без двоеточий или самому символу 🔥 — вернуть эмодзи."""
    value = (user_value or "").strip()
    if not value:
        return None
    if value.startswith(":") and value.endswith(":") and len(value) > 2:
        value = value[1:-1]
    return BY_CODE.get(value) or BY_CHAR.get(value)


def animated_svg(code: str, size: int = 64, font_size: float = 40) -> str:
    """Анимированный SVG эмодзи (генерируется локально, без CDN)."""
    item = BY_CODE.get(code)
    if item is None:
        # LookupError, а не ValueError: роут превращает его в 404, а не в 500.
        raise LookupError(f"Эмодзи не найдено: {code}")
    anim = _ANIMATIONS.get(item["animation"], _ANIMATIONS["pulse"])
    center = size / 2
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        f'viewBox="0 0 {size} {size}" role="img" aria-label="{item["name"]}">'
        f'<title>{item["name"]}</title>'
        f'<g transform="translate({center} {center})">'
        f'<g>{anim}'
        f'<text x="0" y="0" font-size="{font_size}" text-anchor="middle" '
        f'dominant-baseline="central">{item["char"]}</text>'
        f"</g></g></svg>"
    )


def svg_file(code: str, size: int = 64) -> Path:
    """Путь к кэшированному SVG; если нет — сгенерировать и вернуть путь."""
    _INLINE_DIR.mkdir(parents=True, exist_ok=True)
    path = _INLINE_DIR / f"{code}.svg"
    if not path.exists():
        path.write_text(animated_svg(code, size=size), encoding="utf-8")
    return path


_pack_cache: bytes | None = None


def pack_zip() -> bytes:
    """ZIP со всеми SVG + catalog.json — «скачать эмодзи».

    Пак собирается один раз и живёт в памяти: каталог статичен, а сборка на
    каждый запрос — это лишние миллисекунды CPU и мусор для сборщика.
    """
    global _pack_cache
    if _pack_cache is None:
        _pack_cache = _build_pack()
    return _pack_cache


def _build_pack() -> bytes:
    """Собрать ZIP. Небольшой подвыбор (featured) + полный каталог."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        # весь набор из 1870 SVG был бы большой; кладём избранные + каталог целиком
        for e in EMOJI:
            if e["featured"] or e["code"] == "fire":
                zf.writestr(f"emoji/{e['code']}.svg", animated_svg(e["code"]))
        zf.writestr("emoji/catalog.json", json.dumps(catalog(), ensure_ascii=False, indent=2))
        zf.writestr(
            "emoji/README.txt",
            "EventFlow emoji pack (из официального github/gemoji).\n"
            "Каталог: GET /api/v1/emoji · картинка: GET /api/v1/emoji/{code}.svg\n"
            "Всё сгенерировано локально, интернет не нужен.\n",
        )
    return buf.getvalue()