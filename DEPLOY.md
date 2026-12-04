# Деплой на Render (бесплатный хостинг)

Размещает бота и Mini App на Render (render.com), чтобы работали 24/7 с телефона,
независимо от твоего ПК и VPN.

## Шаг 1 — GitHub-репозиторий

1. Зайди на https://github.com → Sign up (если нет аккаунта).
2. Нажми **New repository**, назови `exam-prep-bot`, сделай **Private**, создай.
3. На ПК установи Git (https://git-scm.com) и выполни в папке проекта:

```bash
cd exam-prep-bot
git init
git add .
git commit -m "Exam prep bot"
git branch -M main
git remote add origin https://github.com/ТВОЙ_ЛОГИН/exam-prep-bot.git
git push -u origin main
```

> `.env` с токенами НЕ попадёт в репозиторий (он в `.gitignore`) — это правильно.

## Шаг 2 — Render

1. Зайди на https://render.com → Sign up через GitHub.
2. **New** → **Blueprint** → выбери репозиторий `exam-prep-bot` → **Apply**.
   (Файл `render.yaml` в репозитории сам создаст сервис.)
3. Открой созданный сервис → **Environment** → добавь два секрета:
   - `BOT_TOKEN` = твой токен от @BotFather
   - `AI_API_KEY` = твой ключ DeepSeek/OpenRouter

4. Render пересоберёт и запустит. Подожди, пока статус станет **Live**.

## Шаг 3 — URL и кнопка

После деплоя Render даст адрес вида `https://exam-prep-bot.onrender.com`.
Бот сам:
- поставит webhook на `https://...onrender.com/webhook`;
- `RENDER_EXTERNAL_URL` подставится в `WEBAPP_URL` автоматически.

Открой [@examsdam_bot](https://t.me/examsdam_bot) → кнопка-меню «📚 Подготовка» или `/start`
→ приложение откроется внутри Telegram с телефона.

## Шаг 4 — чтобы не «засыпал» (обязательно)

Render бесплатный «засыпает» после 15 минут без входящих запросов. Чтобы бот работал
круглосуточно, поставь бесплатный пинг:

1. Зайди на https://uptimerobot.com → Sign up (free).
2. **Add New Monitor** → тип **HTTP(s)** → URL: `https://ТВОЙ.onrender.com/health`
   → интервал **5 минут**.
3. Сохрани. Теперь сервис не будет засыпать.

> Холодный старт после сна ~30–50 сек. Пинг каждые 5 мин это убирает.

## Обновление кода

```bash
git add . && git commit -m "update" && git push
```

Render автоматически передеплоит.

---

### Альтернатива без GitHub

Если не хочешь заводить GitHub — скажи, и я помогу с другим способом (ручной деплой,
Replit, или оставим локальный запуск через `run.bat`).
