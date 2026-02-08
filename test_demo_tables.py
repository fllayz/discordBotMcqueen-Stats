#!/usr/bin/env python3
"""
Демонстрационный скрипт для визуализации работы таблиц статистики
Показывает, как выглядят локальные и общие таблицы в консоли
"""

from datetime import datetime
from typing import List, Dict

# Примерные данные из скриншотов
SESSION_1 = {
    "name": "Станция RON - 08.02.2024",
    "date": "08.02.2024 20:30",
    "winner": "MCQUEEN",
    "players": [
        {"name": "Maxim", "kills": 3, "accuracy": 45, "headshot": 30, "damage": 250},
        {"name": "Dmitriy", "kills": 2, "accuracy": 30, "headshot": 22, "damage": 178},
        {"name": "Ivan", "kills": 1, "accuracy": 28, "headshot": 18, "damage": 156},
        {"name": "Sergey", "kills": 2, "accuracy": 35, "headshot": 25, "damage": 145},
        {"name": "Alexander", "kills": 1, "accuracy": 22, "headshot": 15, "damage": 123},
        {"name": "Nikolay", "kills": 1, "accuracy": 20, "headshot": 12, "damage": 98},
        {"name": "Andrey", "kills": 0, "accuracy": 18, "headshot": 10, "damage": 87},
        {"name": "Vladimir", "kills": 1, "accuracy": 25, "headshot": 14, "damage": 76},
    ]
}

SESSION_2 = {
    "name": "Завод - 07.02.2024",
    "date": "07.02.2024 19:15",
    "winner": "MCQUEEN",
    "players": [
        {"name": "Dmitriy", "kills": 4, "accuracy": 52, "headshot": 35, "damage": 310},
        {"name": "Maxim", "kills": 3, "accuracy": 48, "headshot": 28, "damage": 290},
        {"name": "Sergey", "kills": 2, "accuracy": 38, "headshot": 20, "damage": 245},
        {"name": "Ivan", "kills": 2, "accuracy": 35, "headshot": 22, "damage": 210},
        {"name": "Alexander", "kills": 1, "accuracy": 30, "headshot": 18, "damage": 180},
        {"name": "Pavel", "kills": 1, "accuracy": 28, "headshot": 15, "damage": 165},
        {"name": "Andrey", "kills": 1, "accuracy": 25, "headshot": 12, "damage": 145},
        {"name": "Mikhail", "kills": 0, "accuracy": 20, "headshot": 10, "damage": 120},
        {"name": "Vladimir", "kills": 1, "accuracy": 22, "headshot": 14, "damage": 110},
        {"name": "Nikolay", "kills": 0, "accuracy": 18, "headshot": 8, "damage": 95},
    ]
}

SESSION_3 = {
    "name": "Склад - 06.02.2024",
    "date": "06.02.2024 18:00",
    "winner": "MCQUEEN",
    "players": [
        {"name": "Ivan", "kills": 5, "accuracy": 60, "headshot": 40, "damage": 380},
        {"name": "Maxim", "kills": 4, "accuracy": 55, "headshot": 32, "damage": 350},
        {"name": "Dmitriy", "kills": 2, "accuracy": 35, "headshot": 25, "damage": 220},
        {"name": "Sergey", "kills": 3, "accuracy": 42, "headshot": 28, "damage": 215},
        {"name": "Alexander", "kills": 2, "accuracy": 38, "headshot": 22, "damage": 190},
        {"name": "Pavel", "kills": 1, "accuracy": 32, "headshot": 20, "damage": 175},
        {"name": "Mikhail", "kills": 2, "accuracy": 40, "headshot": 25, "damage": 165},
        {"name": "Andrey", "kills": 1, "accuracy": 28, "headshot": 15, "damage": 150},
    ]
}

def print_local_table(session: Dict):
    """Выводит локальную таблицу по одной сессии (как в Discord)"""
    print(f"\n{'='*70}")
    print(f"🏆 Результаты: {session['name']}")
    print(f"{'='*70}")
    print(f"Команда победитель: {session['winner']} 🏆")
    print(f"{'='*70}\n")
    
    # Заголовок таблицы
    print(f"{'#':<4} {'Игрок':<15} {'💀':<5} {'🎯':<6} {'🎯HS':<6} {'💥 Урон':<10}")
    print("━" * 70)
    
    # Сортируем по урону
    sorted_players = sorted(session['players'], key=lambda x: x['damage'], reverse=True)
    
    # Выводим игроков
    for i, player in enumerate(sorted_players, 1):
        print(f"{i:<4} {player['name']:<15} {player['kills']:<5} "
              f"{player['accuracy']:<6} {player['headshot']:<6} {player['damage']:<10}")
    
    print("━" * 70)
    print(f"\n📊 Всего игроков: {len(session['players'])}")
    print(f"📅 Дата: {session['date']}")
    print(f"👤 Загрузил: Admin")
    print()

def calculate_overall_stats(sessions: List[Dict]) -> List[Dict]:
    """Рассчитывает общую статистику по всем сессиям"""
    player_stats = {}
    
    for session in sessions:
        for player in session['players']:
            name = player['name']
            if name not in player_stats:
                player_stats[name] = {
                    'name': name,
                    'sessions': 0,
                    'total_kills': 0,
                    'total_damage': 0
                }
            
            player_stats[name]['sessions'] += 1
            player_stats[name]['total_kills'] += player['kills']
            player_stats[name]['total_damage'] += player['damage']
    
    # Рассчитываем средние значения
    for name, stats in player_stats.items():
        stats['avg_damage'] = stats['total_damage'] / stats['sessions']
    
    # Сортируем по общему урону
    return sorted(player_stats.values(), key=lambda x: x['total_damage'], reverse=True)

def print_overall_table(overall_stats: List[Dict], total_sessions: int):
    """Выводит общую таблицу лидеров (как в Discord)"""
    print(f"\n{'='*80}")
    print(f"🏆 ОБЩАЯ ТАБЛИЦА ЛИДЕРОВ MCQUEEN")
    print(f"{'='*80}")
    print(f"Топ игроков по общему урону за все время")
    print(f"{'='*80}\n")
    
    # Заголовок таблицы
    print(f"{'#':<6} {'Игрок':<15} {'🎮':<6} {'💀':<8} {'💥 Урон':<12} {'📊 Сред':<10}")
    print("━" * 80)
    
    # Медали для топ-3
    medals = {1: "🥇", 2: "🥈", 3: "🥉"}
    
    # Выводим топ-25 игроков
    for i, player in enumerate(overall_stats[:25], 1):
        rank = medals.get(i, f"{i:2d} ")
        print(f"{rank:<6} {player['name']:<15} {player['sessions']:<6} "
              f"{player['total_kills']:<8} {player['total_damage']:<12} {player['avg_damage']:<10.0f}")
    
    print("━" * 80)
    print(f"\n📊 Всего игроков: {len(overall_stats)}")
    print(f"🎮 Всего сессий: {total_sessions}")
    print(f"📅 Обновлено: {datetime.now().strftime('%d.%m.%Y %H:%M')}")
    print()

def print_player_stats(overall_stats: List[Dict], player_name: str):
    """Выводит статистику конкретного игрока"""
    player = next((p for p in overall_stats if p['name'] == player_name), None)
    
    if not player:
        print(f"\n❌ Игрок {player_name} не найден")
        return
    
    # Находим позицию в рейтинге
    rank = next((i for i, p in enumerate(overall_stats, 1) if p['name'] == player_name), None)
    
    print(f"\n{'='*60}")
    print(f"📊 СТАТИСТИКА ИГРОКА: {player_name}")
    print(f"{'='*60}\n")
    
    print(f"🎮 Сессий: {player['sessions']}")
    print(f"💀 Убийств: {player['total_kills']}")
    print(f"💥 Урон: {player['total_damage']}")
    print()
    print("📊 Средние показатели:")
    print(f"   ├─ Убийств за сессию: {player['total_kills'] / player['sessions']:.1f}")
    print(f"   └─ Урона за сессию: {player['avg_damage']:.1f}")
    print()
    print(f"🏆 Место в рейтинге: #{rank}")
    print()

def print_session_history(sessions: List[Dict]):
    """Выводит историю сессий"""
    print(f"\n{'='*70}")
    print(f"📋 ИСТОРИЯ ЗАГРУЖЕННЫХ СЕССИЙ")
    print(f"{'='*70}\n")
    
    for i, session in enumerate(sessions, 1):
        print(f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
        print(f"ID: {125 - i + 1}")
        print(f"📅 {session['date']}")
        print(f"📝 {session['name']}")
        print(f"👥 Игроков: {len(session['players'])}")
        print(f"🏆 Победитель: {session['winner']}")
        print(f"👤 Загрузил: Admin")
        print()

def main():
    """Главная функция демонстрации"""
    sessions = [SESSION_1, SESSION_2, SESSION_3]
    
    print("\n" + "="*80)
    print("🎮 ДЕМОНСТРАЦИЯ РАБОТЫ СИСТЕМЫ СТАТИСТИКИ".center(80))
    print("="*80)
    
    # 1. Локальные таблицы по каждой сессии
    print("\n\n" + "▶"*40)
    print("📊 ЛОКАЛЬНЫЕ ТАБЛИЦЫ ПО СЕССИЯМ".center(80))
    print("▶"*40)
    print("\n(Эти таблицы отправляются в канал локальных таблиц после каждой загрузки)")
    
    for session in sessions:
        print_local_table(session)
        input("\nНажмите Enter для продолжения...")
    
    # 2. Расчет общей статистики
    overall_stats = calculate_overall_stats(sessions)
    
    # 3. Общая таблица лидеров
    print("\n\n" + "▶"*40)
    print("🏆 ОБЩАЯ ТАБЛИЦА ЛИДЕРОВ".center(80))
    print("▶"*40)
    print("\n(Эта таблица обновляется в канале общих таблиц после каждой загрузки)")
    
    print_overall_table(overall_stats, len(sessions))
    input("\nНажмите Enter для продолжения...")
    
    # 4. Статистика отдельных игроков
    print("\n\n" + "▶"*40)
    print("👤 СТАТИСТИКА ОТДЕЛЬНЫХ ИГРОКОВ".center(80))
    print("▶"*40)
    print("\n(Доступна через команду /stats_view <имя>)")
    
    # Показываем статистику топ-3
    for player_name in ['Maxim', 'Dmitriy', 'Ivan']:
        print_player_stats(overall_stats, player_name)
        input("\nНажмите Enter для продолжения...")
    
    # 5. История сессий
    print("\n\n" + "▶"*40)
    print("📋 ИСТОРИЯ СЕССИЙ".center(80))
    print("▶"*40)
    print("\n(Доступна через команду /stats_sessions)")
    
    print_session_history(sessions)
    
    # Итоговая информация
    print("\n\n" + "="*80)
    print("✅ СИСТЕМА ГОТОВА К РАБОТЕ".center(80))
    print("="*80)
    print("""
Что было продемонстрировано:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

1️⃣  ЛОКАЛЬНЫЕ ТАБЛИЦЫ
    ├─ Создаются для каждой сессии
    ├─ Показывают результаты одного мероприятия
    ├─ Сортировка по урону (от большего к меньшему)
    ├─ Отображают: убийства, точность, хедшоты, урон
    └─ Отправляются в канал локальных таблиц

2️⃣  ОБЩАЯ ТАБЛИЦА ЛИДЕРОВ
    ├─ Обновляется после каждой сессии
    ├─ Показывает топ-25 игроков по общему урону
    ├─ Медали для топ-3 (🥇🥈🥉)
    ├─ Статистика: сессии, убийства, урон, средний урон
    └─ Отправляется в канал общих таблиц

3️⃣  ПЕРСОНАЛЬНАЯ СТАТИСТИКА
    ├─ Доступна через /stats_view <имя>
    ├─ Показывает все показатели игрока
    ├─ Средние значения за сессию
    └─ Место в общем рейтинге

4️⃣  ИСТОРИЯ СЕССИЙ
    ├─ Доступна через /stats_sessions
    ├─ Показывает последние 10-25 сессий
    ├─ Информация о каждой загрузке
    └─ Количество игроков и победитель

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

🔧 Как использовать:
   1. Настройте каналы через /menu → ⚙️ Настройки → 📊 Статистика
   2. Загрузите скриншот через /stats_upload или меню
   3. Бот автоматически распознает и обработает данные
   4. Таблицы отправятся в настроенные каналы

🎯 Особенности:
   ✓ Автоматическое распознавание OCR (Tesseract)
   ✓ Определение команды-победителя по зелёной подсветке
   ✓ Извлечение только имени из ника (Maxim_Varlamov → Maxim)
   ✓ Фильтрация проигравшей команды
   ✓ Сортировка по урону
   ✓ Автоматическое обновление таблиц
   ✓ Хранение полной истории

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    """)
    
    print("\n📝 Подробную документацию смотрите в файлах:")
    print("   - DEMO_TABLES.md")
    print("   - STATS_SETUP.md")
    print("   - README.md")
    print()

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n👋 Демонстрация прервана")
    except Exception as e:
        print(f"\n\n❌ Ошибка: {e}")

