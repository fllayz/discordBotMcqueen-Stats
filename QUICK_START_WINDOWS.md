# 🚀 Быстрый старт для Windows

## 📥 Шаг 1: Скачайте файл

**discord_bot_complete.zip** (121 KB)

## 📦 Шаг 2: Распакуйте архив

1. Щелкните правой кнопкой по файлу `discord_bot_complete.zip`
2. Выберите "Извлечь все..." или "Extract All..."
3. Выберите папку для распаковки (например, `C:\Discord_Bot`)

## 🐍 Шаг 3: Установите Python

Если Python еще не установлен:

1. Скачайте Python 3.11+ с https://www.python.org/downloads/
2. **ВАЖНО:** При установке отметьте галочку "Add Python to PATH"
3. Нажмите "Install Now"

## ⚙️ Шаг 4: Установите зависимости

Откройте **Command Prompt** (cmd) или **PowerShell** в папке проекта:

```cmd
cd C:\Discord_Bot\webapp

# Создайте виртуальное окружение
python -m venv venv

# Активируйте его
venv\Scripts\activate

# Установите зависимости
pip install -r requirements.txt
```

## 🔑 Шаг 5: Получите токен Discord бота

1. Откройте https://discord.com/developers/applications
2. Нажмите "New Application"
3. Дайте название боту (например, "McQueen Bot")
4. Перейдите в раздел **"Bot"**
5. Нажмите "Add Bot" → "Yes, do it!"
6. **Включите все Privileged Gateway Intents:**
   - ✅ PRESENCE INTENT
   - ✅ SERVER MEMBERS INTENT
   - ✅ MESSAGE CONTENT INTENT
7. Нажмите "Reset Token" и **скопируйте токен** (он показывается только один раз!)

## 📝 Шаг 6: Настройте .env файл

1. В папке `webapp` найдите файл `.env.example`
2. Скопируйте его и переименуйте в `.env` (без ".example")
3. Откройте `.env` в Блокноте или любом текстовом редакторе
4. Найдите строку `DISCORD_TOKEN=YOUR_DISCORD_BOT_TOKEN_HERE`
5. Вставьте ваш токен вместо `YOUR_DISCORD_BOT_TOKEN_HERE`

**Пример:**
```env
DISCORD_TOKEN=YOUR_ACTUAL_DISCORD_BOT_TOKEN_HERE
COMMAND_PREFIX=!
DATABASE_URL=sqlite+aiosqlite:///./bot.db
REDIS_URL=redis://redis:6379/0
WEB_HOST=0.0.0.0
WEB_PORT=8000
WEB_SECRET_KEY=your_random_secret_key_here
ENVIRONMENT=development
DEV_GUILD_ID=
```

## 🔗 Шаг 7: Добавьте бота на сервер

1. В Discord Developer Portal перейдите в **OAuth2** → **URL Generator**
2. Выберите **scopes:**
   - ✅ bot
   - ✅ applications.commands
3. Выберите **Bot Permissions:**
   - ✅ Administrator (для простоты)
   - Или выберите конкретные права:
     - Read Messages/View Channels
     - Send Messages
     - Create Public/Private Threads
     - Manage Threads
     - Embed Links
     - Attach Files
     - Read Message History
     - Add Reactions
     - Manage Channels
     - Manage Roles
4. Скопируйте сгенерированную ссылку
5. Откройте её в браузере и добавьте бота на ваш сервер

## 🗄️ Шаг 8: Создайте базу данных

```cmd
# Убедитесь что виртуальное окружение активно (должно быть "(venv)" в начале строки)
venv\Scripts\activate

# Примените миграции
alembic upgrade head
```

Вы должны увидеть:
```
INFO  [alembic.runtime.migration] Context impl SQLiteImpl.
INFO  [alembic.runtime.migration] Will assume non-transactional DDL.
INFO  [alembic.runtime.migration] Running upgrade  -> 475ea36625a7, init models
INFO  [alembic.runtime.migration] Running upgrade 475ea36625a7 -> 62c880fa4570, add channel_settings table
INFO  [alembic.runtime.migration] Running upgrade 62c880fa4570 -> a1b2c3d4e5f6, add gathering system
INFO  [alembic.runtime.migration] Running upgrade a1b2c3d4e5f6 -> b2c3d4e5f6g7, add rollback system
```

## 🎉 Шаг 9: Запустите бота!

```cmd
python main.py
```

Вы должны увидеть:
```
INFO     discord.client: logging in using static token
INFO     bot: Loaded extension cogs.voice_system
INFO     bot: Loaded extension cogs.ticket_system
...
INFO     bot: Synced application commands for guild XXXXX.
INFO     bot: Logged in as BotName (123456789)
```

## ✅ Шаг 10: Проверьте работу

В Discord на вашем сервере:

1. Бот должен быть **онлайн** (зеленый статус)
2. Введите `/` в чате - должен появиться список команд бота
3. Попробуйте команду `/ping` или `!ping`

## 📚 Доступные команды

### Система сборов
- `/collect create` - Создать сбор/событие
- `/collect list` - Список активных сборов
- `/collect my` - Ваши сборы

### Система откатов МП
- `/rollback` - Создать откат (автоматически создается приватная ветка)
- `/rollback_admin list` - Список всех откатов (только админы)
- `/rollback_admin view <id>` - Просмотр отката (только админы)

### Заявки в семью
- `/setup_family_panel` - Создать панель заявок (только админы)
- `/family_review_panel` - Панель проверки заявок (только админы)

### Голосовые каналы
- `!my_temp_channel` - Создать свой временный канал
- `!set_creation_channel` - Настроить канал создания (только админы)

### Общее
- `/menu` - Главное меню бота
- `!ping` - Проверка работы

## ⚠️ Решение проблем

### Бот не запускается

**"python" не является внутренней или внешней командой**
```cmd
# Решение: Переустановите Python и отметьте "Add Python to PATH"
# Или используйте полный путь: C:\Python311\python.exe main.py
```

**ModuleNotFoundError: No module named 'discord'**
```cmd
# Решение: Активируйте виртуальное окружение и установите зависимости
venv\Scripts\activate
pip install -r requirements.txt
```

**Invalid Token**
```cmd
# Решение: Проверьте токен в .env файле
# Убедитесь, что нет лишних пробелов или кавычек
# Токен должен быть без DISCORD_TOKEN= в начале
```

### Команды не появляются

**Slash-команды (/) не видны**
- Подождите до 1 часа (глобальная синхронизация)
- Или добавьте ID вашего сервера в `.env` в параметр `DEV_GUILD_ID`
- Перезапустите бота после изменения .env

**Текстовые команды (!) не работают**
- Проверьте `COMMAND_PREFIX` в .env (по умолчанию `!`)
- Убедитесь, что бот имеет право читать сообщения
- Проверьте, что **MESSAGE CONTENT INTENT** включен

### База данных

**No such table**
```cmd
# Решение: Примените миграции
alembic upgrade head
```

**Database is locked**
```cmd
# Решение: Закройте все другие программы, использующие bot.db
# Перезапустите бота
```

## 🔄 Остановка бота

Нажмите **Ctrl+C** в окне Command Prompt/PowerShell

## 🔁 Перезапуск бота

```cmd
cd C:\Discord_Bot\webapp
venv\Scripts\activate
python main.py
```

## 📁 Структура файлов

```
webapp/
├── main.py              # ← Запускайте этот файл
├── .env                 # ← Ваши настройки (токен и т.д.)
├── requirements.txt     # Зависимости Python
├── bot.db              # База данных (создается автоматически)
├── cogs/               # Модули команд (15 файлов)
├── database/           # Модели и миграции БД
├── config/             # Настройки
└── utils/              # Утилиты
```

## 💾 Резервное копирование

Регулярно делайте копию файла `bot.db`:
```cmd
copy bot.db bot.db.backup
```

## 🆘 Нужна помощь?

- **README.md** - Полная документация в папке проекта
- **GitHub Issues:** https://github.com/fllayz/discordBotMcqueen/issues

## ✨ Успешной работы!

Ваш Discord бот McQueen готов к работе! 🚗💨

---

**Совет:** Создайте файл `start_bot.bat` для быстрого запуска:

```batch
@echo off
cd C:\Discord_Bot\webapp
call venv\Scripts\activate
python main.py
pause
```

Просто дважды кликните по `start_bot.bat` чтобы запустить бота!
