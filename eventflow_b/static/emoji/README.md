# EventFlow emoji

Анимированные SVG-эмодзи (анимация внутри файла, SMIL — интернет не нужен).

## Использование

```html
<img src="/static/emoji/fire.svg" width="32" height="32" alt="огонь">
```

В приложении тот же набор доступен через API:

- `GET /api/v1/emoji` — каталог (каждый элемент содержит inline-SVG и data-URI);
- `GET /api/v1/emoji/{code}.svg` — одна картинка;
- `GET /api/v1/emoji/pack.zip` — скачать весь набор.

## Обновление

```powershell
.venv\Scripts\python.exe scripts\build_emoji_repo.py
```
