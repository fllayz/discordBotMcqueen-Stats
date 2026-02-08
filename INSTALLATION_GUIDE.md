# 🚀 Руководство по установке Discord Bot McQueen

## 📦 Скачивание

Архив проекта: `discord_bot_complete.tar.gz` (224 KB)

## 📋 Требования

- Python 3.11+
- PostgreSQL 16 (опционально, можно использовать SQLite)
- Redis 7 (опционально)

## 🔧 Установка

### Вариант 1: Быстрый старт (SQLite)

```bash
# 1. Распаковать архив
tar -xzf discord_bot_complete.tar.gz
cd webapp

# 2. Создать виртуальное окружение
python3 -m venv venv
source venv/bin/activate  # Linux/Mac
# или
venv\Scripts\activate  # Windows

# 3. Установить зависимости
pip install -r requirements.txt

# 4. Создать .env файл
cp .env.example .env

# 5. Отредактировать .env (ОБЯЗАТЕЛЬНО!)
nano .env
# Установите свой DISCORD_TOKEN

# 6. Применить миграции
alembic upgrade head

# 7. Запустить бота
python main.py
```

### Вариант 2: С Docker (рекомендуется для продакшена)

```bash
# 1. Распаковать архив
tar -xzf discord_bot_complete.tar.gz
cd webapp

# 2. Создать .env файл
cp .env.example .env
nano .env
# Установите свой DISCORD_TOKEN

# 3. Запустить через docker-compose
docker-compose up -d

# 4. Проверить логи
docker-compose logs -f bot
```

## ⚙️ Конфигурация .env

Откройте файл `.env` и настройте следующие параметры:

```env
# ОБЯЗАТЕЛЬНО: Токен вашего Discord бота
DISCORD_TOKEN=YOUR_BOT_TOKEN_HERE

# Префикс для текстовых команд
COMMAND_PREFIX=!

# База данных (SQLite по умолчанию)
DATABASE_URL=sqlite+aiosqlite:///./bot.db
# Для PostgreSQL:
# DATABASE_URL=postgresql+psycopg2://user:password@localhost:5432/discord_bot

# Redis (опционально)
REDIS_URL=redis://localhost:6379/0

# Веб-панель (опционально)
WEB_HOST=0.0.0.0
WEB_PORT=8000
WEB_SECRET_KEY=CHANGE_ME_TO_RANDOM_STRING

# Режим разработки
ENVIRONMENT=development

# ID гильдии для тестирования (опционально)
DEV_GUILD_ID=YOUR_GUILD_ID_HERE
```

## 🤖 Получение токена Discord бота

1. Перейдите на https://discord.com/developers/applications
2. Нажмите "New Application"
3. Дайте название вашему боту
4. Перейдите в раздел "Bot"
5. Нажмите "Add Bot"
6. Включите следующие **Privileged Gateway Intents**:
   - ✅ PRESENCE INTENT
   - ✅ SERVER MEMBERS INTENT
   - ✅ MESSAGE CONTENT INTENT
7. Нажмите "Reset Token" и скопируйте токен
8. Вставьте токен в `.env` файл в параметр `DISCORD_TOKEN`

## 🔗 Добавление бота на сервер

1. В разделе "OAuth2" → "URL Generator" выберите:
   - **Scopes:** `bot`, `applications.commands`
   - **Bot Permissions:**
     - ✅ Administrator (для полного функционала)
     - Или минимальные права:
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

2. Скопируйте сгенерированную ссылку и откройте в браузере
3. Выберите сервер и подтвердите права

## 📚 Системы бота

### 1. Система сборов/событий
```bash
/collect create    # Создать сбор
/collect list      # Список сборов
/collect my        # Мои сборы
```

**Админские команды:**
```bash
/gather_admin close <id>      # Закрыть сбор
/gather_admin stats           # Статистика
/gather_admin export <id>     # Экспорт участников
```

**Шаблоны:**
```bash
/gather_template create       # Создать шаблон
/gather_template use <id>     # Использовать шаблон
```

### 2. Система откатов МП
```bash
/rollback    # Создать откат (автоматически создается приватная ветка)
```

**Админские команды:**
```bash
/rollback_admin list              # Список откатов
/rollback_admin view <id>         # Просмотр отката
/rollback_admin assign <id>       # Назначить ответственного
/rollback_admin status <id>       # Изменить статус
/rollback_admin resolve <id>      # Решить откат
/rollback_admin reject <id>       # Отклонить откат
/rollback_admin stats             # Статистика
/rollback_admin history <id>      # История сообщений (анти-слив)
```

### 3. Система заявок в семью
```bash
/setup_family_panel          # Создать панель заявок
/family_review_panel         # Панель проверки заявок
/setup_family_roles          # Настроить роли
/setup_log_channels          # Настроить логирование
```

### 4. Временные голосовые каналы
```bash
!my_temp_channel             # Создать свой канал
!set_creation_channel        # Настроить канал создания (админ)
!temp_channel_menu           # Меню управления
```

## 🗄️ База данных

### Применение миграций

```bash
# Просмотр текущей версии БД
alembic current

# Применить все миграции
alembic upgrade head

# Откатить последнюю миграцию
alembic downgrade -1

# Откатить все миграции
alembic downgrade base
```

### Создание новой миграции

```bash
# Автогенерация на основе изменений в models.py
alembic revision --autogenerate -m "описание изменений"

# Ручное создание миграции
alembic revision -m "описание изменений"
```

## 🐛 Отладка

### Проверка логов

```bash
# Логи записываются в файл bot.log
tail -f bot.log

# Или в консоли при запуске
python main.py
```

### Проверка подключения к БД

```bash
python
>>> from database.session import async_session
>>> import asyncio
>>> async def test():
...     async with async_session() as db:
...         print("Connected!")
>>> asyncio.run(test())
```

### Синхронизация команд Discord

Если команды не появляются в Discord:

```python
# В main.py уже настроена автосинхронизация
# Но можно форсировать синхронизацию через Discord Developer Portal
# Или подождите до 1 часа для глобальных команд
```

## 📁 Структура проекта

```
webapp/
├── main.py                          # Точка входа
├── requirements.txt                 # Зависимости
├── .env.example                     # Пример конфигурации
├── Dockerfile                       # Docker образ
├── docker-compose.yml               # Docker Compose
├── alembic.ini                      # Конфигурация Alembic
│
├── config/
│   └── settings.py                  # Настройки через Pydantic
│
├── database/
│   ├── models.py                    # Модели SQLAlchemy
│   ├── session.py                   # Сессия БД
│   └── migrations/                  # Миграции Alembic
│       └── versions/
│           ├── 475ea36625a7_init_models.py
│           ├── 62c880fa4570_add_channel_settings_table.py
│           ├── a1b2c3d4e5f6_add_gathering_system.py
│           └── b2c3d4e5f6g7_add_rollback_system.py
│
├── cogs/                            # Модули команд
│   ├── voice_system.py              # Временные каналы
│   ├── family_applications.py       # Заявки в семью
│   ├── collect_system.py            # Система сборов
│   ├── collect_admin.py             # Админка сборов
│   ├── collect_templates.py         # Шаблоны сборов
│   ├── rollback_system.py           # Система откатов
│   ├── rollback_admin.py            # Админка откатов
│   ├── inline_menu.py               # Главное меню
│   ├── ticket_system.py             # Тикеты (заглушка)
│   ├── role_system.py               # Роли (заглушка)
│   ├── notification_system.py       # Уведомления (заглушка)
│   ├── admin_panel.py               # Админ-панель (заглушка)
│   └── dashboard.py                 # Дашборд (заглушка)
│
├── utils/
│   ├── helpers.py                   # Вспомогательные функции
│   ├── decorators.py                # Декораторы
│   └── validators.py                # Валидаторы
│
└── web_panel/
    └── app.py                       # FastAPI веб-панель (заглушка)
```

## ⚠️ Важные замечания

### 1. Безопасность
- ❗ Никогда не коммитьте `.env` файл с токенами
- ❗ Меняйте `WEB_SECRET_KEY` на случайную строку
- ❗ В продакшене используйте PostgreSQL вместо SQLite
- ❗ Настройте firewall для защиты БД

### 2. Производительность
- SQLite подходит только для тестирования
- Для продакшена используйте PostgreSQL
- Redis рекомендуется для кеширования

### 3. Резервное копирование
```bash
# SQLite
cp bot.db bot.db.backup

# PostgreSQL
pg_dump discord_bot > backup.sql
```

### 4. Обновление зависимостей
```bash
pip install --upgrade -r requirements.txt
```

## 🆘 Решение проблем

### Бот не запускается

**Проблема:** `ModuleNotFoundError`
```bash
# Решение: переустановите зависимости
pip install -r requirements.txt --force-reinstall
```

**Проблема:** `Invalid token`
```bash
# Решение: проверьте DISCORD_TOKEN в .env
# Убедитесь, что нет пробелов и кавычек
```

**Проблема:** `Intents error`
```bash
# Решение: включите Privileged Gateway Intents в Discord Developer Portal
```

### Команды не работают

**Проблема:** Slash-команды не появляются
```bash
# Решение: подождите до 1 часа для глобальных команд
# Или используйте DEV_GUILD_ID для мгновенной синхронизации
```

**Проблема:** Текстовые команды не работают
```bash
# Решение: проверьте COMMAND_PREFIX в .env (по умолчанию "!")
```

### База данных

**Проблема:** `No such table`
```bash
# Решение: примените миграции
alembic upgrade head
```

**Проблема:** `Database is locked` (SQLite)
```bash
# Решение: перейдите на PostgreSQL или перезапустите бота
```

## 📞 Поддержка

- **Документация:** См. README.md
- **Issues:** https://github.com/fllayz/discordBotMcqueen/issues
- **Pull Requests:** https://github.com/fllayz/discordBotMcqueen/pulls

## 🎉 Готово!

Ваш бот должен быть запущен и готов к работе!

Проверьте в Discord:
1. Бот онлайн (зеленый статус)
2. Введите `/` чтобы увидеть список команд
3. Или `!ping` для проверки текстовых команд

**Успешной работы! 🚗💨**
