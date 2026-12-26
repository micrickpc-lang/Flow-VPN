# FlowVPN

Telegram-бот для управления подписками. В главном меню пользователь видит доступные действия, а при активной подписке может открыть ссылку подключения. Бот хранит данные в SQLite, запрашивает доступ у Remnawave и проверяет статус платежей через API ЮKassa.

## Локальный запуск

Для разработки используйте отдельного бота, тестовый магазин и отдельную базу. Команды для PowerShell и Python 3.12 выполняются из корня проекта.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Заполните [настройки](.env.example) в локальном `.env`. Перед первым запуском замените все идентификаторы владельцев и поддержки на свои.

| Назначение | Переменные |
| --- | --- |
| Telegram и роли | `BOT_TOKEN`, `OWNER_ID`, `SECOND_OWNER_ID`, `SUPPORT_ID`, `SUPPORT_USERNAME` |
| Выдача доступа | `REMNAWAVE_URL`, `REMNAWAVE_TOKEN`, `REMNAWAVE_DEFAULT_SQUAD_UUID` |
| Платежи | `YOOKASSA_SHOP_ID`, `YOOKASSA_SECRET_KEY`, `PAYMENT_RETURN_URL` |
| Хранение и опрос | `DATABASE_PATH` (по умолчанию `data/bot.db`), `PAYMENT_POLL_SECONDS` (30 секунд) |

```powershell
.\.venv\Scripts\python.exe bot.py
```

Бот получает обновления через long polling. Для одного токена запускайте один процесс. Откройте личный чат, отправьте `/start` и проверьте смену языка. У обычного пользователя не должно быть кнопки администрирования.

## Устройство проекта

- [bot.py](bot.py) обрабатывает команды, переходы между экранами и проверку платежей.
- [services.py](services.py) содержит клиенты внешних сервисов.
- [database.py](database.py) создаёт таблицы и управляет соединением с SQLite.
- [keyboards.py](keyboards.py) и [texts.py](texts.py) задают меню и тексты интерфейса.

Перед обновлением остановите процесс и сделайте резервную копию базы. Не включайте в коммиты файл `.env`, базы данных и персональные ссылки подписчиков.
