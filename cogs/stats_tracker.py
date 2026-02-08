"""
Система отслеживания статистики игроков через скриншоты
Распознает статистику со скриншотов с помощью Tesseract OCR и сохраняет в базу данных
"""
import io
import re
import aiohttp
from datetime import datetime
from typing import List, Dict, Optional, Tuple

import discord
from discord import app_commands
from discord.ext import commands
from PIL import Image
import pytesseract
import cv2
import numpy as np
from sqlalchemy import select, and_, desc

from database.session import async_session
from database.models import PlayerStats, PlayerStatsHistory, StatsSession, ChannelSettings


class StatsUploadModal(discord.ui.Modal, title="Загрузка статистики"):
    """Модальное окно для загрузки статистики"""
    
    session_name = discord.ui.TextInput(
        label="Название сессии",
        placeholder="Например: Станция RON - 08.02.2024",
        required=True,
        max_length=255,
    )
    
    team_name = discord.ui.TextInput(
        label="Название семьи",
        placeholder="Например: MCQUEEN или Rockefeller",
        required=True,
        max_length=50,
    )
    
    notes = discord.ui.TextInput(
        label="Примечания (необязательно)",
        style=discord.TextStyle.paragraph,
        placeholder="Дополнительная информация о сессии...",
        required=False,
        max_length=500,
    )
    
    def __init__(self, cog: "StatsTracker"):
        super().__init__()
        self.cog = cog
        self.session_data = {}
    
    async def on_submit(self, interaction: discord.Interaction):
        self.session_data["session_name"] = self.session_name.value
        self.session_data["team_name"] = self.team_name.value.strip()
        self.session_data["notes"] = self.notes.value or None
        
        await interaction.response.send_message(
            f"📸 **Отлично! Отслеживаем семью: {self.team_name.value}**\n\n"
            "Теперь отправьте скриншот статистики.\n"
            "Прикрепите изображение к следующему сообщению в этом канале.\n"
            f"Бот извлечёт статистику только для семьи **{self.team_name.value}**.",
            ephemeral=True
        )
        
        # Сохраняем данные сессии для последующей обработки
        self.cog.pending_sessions[interaction.user.id] = self.session_data


class StatsTracker(commands.Cog):
    """Система отслеживания статистики игроков"""
    
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        # Словарь для хранения ожидающих загрузки сессий
        self.pending_sessions: Dict[int, Dict] = {}
    
    async def download_image(self, image_url: str) -> Image.Image:
        """Скачивание изображения по URL"""
        async with aiohttp.ClientSession() as session:
            async with session.get(image_url) as response:
                if response.status == 200:
                    image_data = await response.read()
                    return Image.open(io.BytesIO(image_data))
                else:
                    raise Exception(f"Failed to download image: {response.status}")
    
    def preprocess_image(self, image: Image.Image) -> np.ndarray:
        """
        Предобработка изображения для улучшения распознавания OCR
        """
        # Конвертируем в numpy array
        img_array = np.array(image)
        
        # Конвертируем в grayscale
        if len(img_array.shape) == 3:
            gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
        else:
            gray = img_array
        
        # Увеличиваем контраст
        gray = cv2.convertScaleAbs(gray, alpha=1.5, beta=0)
        
        # Применяем бинаризацию (адаптивный порог)
        binary = cv2.adaptiveThreshold(
            gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, 
            cv2.THRESH_BINARY, 11, 2
        )
        
        # Убираем шум
        denoised = cv2.fastNlMeansDenoising(binary)
        
        return denoised
    
    def detect_winning_team(self, image: Image.Image) -> str:
        """
        Определяет выигравшую команду по зеленой подсветке
        Ищет текст "MCQUEEN" или "Rockefeller" в верхней части изображения
        """
        # Берем только верхнюю часть изображения (первые 15%)
        width, height = image.size
        top_section = image.crop((0, 0, width, int(height * 0.15)))
        
        # Конвертируем в numpy для анализа цветов
        img_array = np.array(top_section)
        
        # Ищем зеленые пиксели (подсветка победителя)
        # HSV более надежен для определения цвета
        hsv = cv2.cvtColor(img_array, cv2.COLOR_RGB2HSV)
        
        # Диапазон для зеленого цвета
        lower_green = np.array([40, 40, 40])
        upper_green = np.array([80, 255, 255])
        
        mask = cv2.inRange(hsv, lower_green, upper_green)
        
        # Применяем OCR к верхней части
        text = pytesseract.image_to_string(top_section)
        text_upper = text.upper()
        
        # Подсчитываем зеленые пиксели в разных половинах
        left_half = mask[:, :width//2]
        right_half = mask[:, width//2:]
        
        left_green = np.sum(left_half > 0)
        right_green = np.sum(right_half > 0)
        
        # Определяем победителя
        if "MCQUEEN" in text_upper and left_green > right_green:
            return "MCQUEEN"
        elif "ROCKEFELLER" in text_upper and right_green > left_green:
            return "Rockefeller"
        elif "MCQUEEN" in text_upper:
            return "MCQUEEN"
        elif "ROCKEFELLER" in text_upper:
            return "Rockefeller"
        
        # По умолчанию левая команда
        return "MCQUEEN" if left_green > right_green else "Rockefeller"
    
    def extract_player_name(self, full_text: str) -> str:
        """
        Извлекает только имя игрока (первое слово до _)
        Например: Maxim_Varlamov -> Maxim
        """
        # Убираем лишние символы
        text = full_text.strip()
        
        # Разделяем по _
        parts = text.split('_')
        if parts:
            # Берем только первую часть (имя)
            name = parts[0].strip()
            # Убираем точки и другие артефакты
            name = re.sub(r'[^a-zA-Zа-яА-Я0-9]', '', name)
            return name
        
        return text
    
    def parse_stat_value(self, text: str, is_percentage: bool = False) -> int:
        """
        Парсит числовое значение из текста
        """
        # Убираем все кроме цифр
        digits = re.sub(r'[^0-9]', '', text)
        
        if digits:
            value = int(digits)
            # Проверяем разумность значений
            if is_percentage:
                # Процент не может быть больше 100
                if value > 100:
                    # Возможно OCR прочитал как 1000 вместо 100
                    value = min(value // 10, 100)
                return min(value, 100)
            return value
        return 0
    
    async def parse_stats_from_image(self, image_url: str, target_team: Optional[str] = None) -> Tuple[List[Dict], str]:
        """
        Парсинг статистики из изображения с помощью Tesseract OCR
        
        Args:
            image_url: URL изображения для обработки
            target_team: Название целевой команды (если не указано, определяется автоматически)
        
        Возвращает: (список игроков, название команды)
        """
        try:
            # Скачиваем изображение
            image = await self.download_image(image_url)
            
            # Определяем целевую команду
            if target_team:
                # Используем указанную команду
                winning_team = target_team.strip()
            else:
                # Определяем автоматически по зелёной подсветке
                winning_team = self.detect_winning_team(image)
            
            # Предобработка изображения
            processed = self.preprocess_image(image)
            
            # Применяем OCR
            # Используем --psm 6 для обработки блока текста
            custom_config = r'--oem 3 --psm 6'
            ocr_data = pytesseract.image_to_data(
                processed, 
                output_type=pytesseract.Output.DICT,
                config=custom_config,
                lang='eng+rus'
            )
            
            # Группируем текст по строкам
            lines = {}
            for i, text in enumerate(ocr_data['text']):
                if text.strip():
                    line_num = ocr_data['line_num'][i]
                    if line_num not in lines:
                        lines[line_num] = []
                    lines[line_num].append({
                        'text': text,
                        'left': ocr_data['left'][i],
                        'conf': ocr_data['conf'][i]
                    })
            
            # Определяем ширину изображения для разделения на левую и правую половины
            img_width = image.width
            mid_point = img_width // 2
            
            # Ищем строки с данными игроков
            stats_data = []
            
            for line_num, words in lines.items():
                # Сортируем слова по позиции X (слева направо)
                words.sort(key=lambda x: x['left'])
                
                # Объединяем текст строки
                line_text = ' '.join([w['text'] for w in words])
                
                # Пропускаем заголовки и служебные строки
                if any(skip in line_text.upper() for skip in ['ИМЯ', 'NAME', 'MCQUEEN', 'ROCKEFELLER', 'СТАНЦИЯ']):
                    continue
                
                # Пытаемся распарсить строку с данными игрока
                # Формат: Имя_Фамилия Убийства Точность% Хедшот% Урон
                tokens = [w['text'] for w in words if w['conf'] > 30]  # Фильтруем по уверенности
                
                if len(tokens) >= 5:
                    try:
                        # Определяем в какой половине экрана находится игрок
                        # Берем позицию первого слова (имя игрока)
                        player_position = words[0]['left']
                        is_left_side = player_position < mid_point
                        
                        # Определяем команду игрока на основе позиции
                        # Если целевая команда указана, фильтруем по стороне
                        if target_team:
                            # Нормализуем название команды для сравнения
                            target_upper = target_team.upper()
                            
                            # Определяем на какой стороне должна быть целевая команда
                            # MCQUEEN обычно слева, Rockefeller справа
                            if 'MCQUEEN' in target_upper:
                                if not is_left_side:
                                    continue  # Пропускаем игроков справа
                            elif 'ROCK' in target_upper:
                                if is_left_side:
                                    continue  # Пропускаем игроков слева
                        
                        # Первый токен - имя игрока
                        player_name = self.extract_player_name(tokens[0])
                        
                        # Пропускаем если имя слишком короткое
                        if len(player_name) < 2:
                            continue
                        
                        # Следующие токены - статистика
                        kills = self.parse_stat_value(tokens[1])
                        accuracy = self.parse_stat_value(tokens[2], is_percentage=True)
                        headshot_rate = self.parse_stat_value(tokens[3], is_percentage=True)
                        
                        # Урон может быть в конце
                        damage = 0
                        for i in range(4, len(tokens)):
                            parsed_damage = self.parse_stat_value(tokens[i])
                            if parsed_damage > 0:
                                damage = max(damage, parsed_damage)
                        
                        # Добавляем игрока только если есть хоть какая-то статистика
                        if damage > 0 or kills > 0:
                            stats_data.append({
                                'player_name': player_name,
                                'kills': kills,
                                'accuracy': accuracy,
                                'headshot_rate': headshot_rate,
                                'damage': damage,
                                'team': winning_team
                            })
                    except Exception as e:
                        # Пропускаем строки с ошибками парсинга
                        continue
            
            # Сортируем по урону (от большего к меньшему)
            stats_data.sort(key=lambda x: x['damage'], reverse=True)
            
            return stats_data, winning_team
            
        except Exception as e:
            print(f"Error parsing image: {e}")
            # В случае ошибки возвращаем пустой список
            return [], "Unknown"
    
    async def extract_stats_with_ai(self, image_url: str) -> List[Dict]:
        """
        Извлечение статистики с помощью AI (GPT-4 Vision или аналог)
        """
        from utils.image_analyzer import analyze_stats_image
        
        # Используем AI для распознавания статистики
        # Это будет вызывать внешний API для анализа изображения
        instruction = """
        Проанализируй этот скриншот статистики игры и извлеки следующую информацию для каждого игрока:
        
        1. Имя игрока (колонка "Имя")
        2. Количество убийств (иконка черепа)
        3. Процент попаданий (иконка прицела с %)
        4. Процент в голову (иконка прицела с %)
        5. Общий урон (последняя колонка с числом)
        
        Верни данные в формате JSON массива объектов:
        [
            {
                "player_name": "Dmitriy_Ma...",
                "kills": 2,
                "accuracy": 30,
                "headshot_rate": 22,
                "damage": 178,
                "team": "MCQUEEN"
            },
            ...
        ]
        
        ВАЖНО: Распознай ВСЕ строки из обеих колонок (MCQUEEN и Rockefeller).
        """
        
        # Здесь будет вызов API для анализа изображения
        # result = await analyze_stats_image(image_url, instruction)
        
        # Для демонстрации возвращаем пример
        return []
    
    async def save_stats_to_db(
        self, 
        guild_id: int, 
        user_id: int, 
        session_name: str,
        stats_data: List[Dict],
        image_url: str,
        notes: Optional[str] = None
    ):
        """Сохранение статистики в базу данных"""
        async with async_session() as db:
            # Создаем сессию статистики
            new_session = StatsSession(
                guild_id=guild_id,
                uploaded_by=user_id,
                session_name=session_name,
                session_date=datetime.utcnow(),
                image_url=image_url,
                notes=notes,
                total_players=len(stats_data)
            )
            
            db.add(new_session)
            await db.commit()
            await db.refresh(new_session)
            
            # Сохраняем статистику каждого игрока
            for player_data in stats_data:
                player_name = player_data.get("player_name", "Unknown")
                team = player_data.get("team", "Unknown")
                
                # Проверяем, есть ли уже запись для этого игрока
                stmt = select(PlayerStats).where(
                    and_(
                        PlayerStats.guild_id == guild_id,
                        PlayerStats.player_name == player_name
                    )
                )
                result = await db.execute(stmt)
                player_stats = result.scalar_one_or_none()
                
                # Если игрока нет, создаем новую запись
                if not player_stats:
                    player_stats = PlayerStats(
                        guild_id=guild_id,
                        player_name=player_name,
                        total_kills=0,
                        total_damage=0,
                        sessions_played=0
                    )
                    db.add(player_stats)
                    await db.commit()
                    await db.refresh(player_stats)
                
                # Обновляем общую статистику
                player_stats.total_kills += player_data.get("kills", 0)
                player_stats.total_damage += player_data.get("damage", 0)
                player_stats.sessions_played += 1
                player_stats.last_seen = datetime.utcnow()
                
                # Создаем запись истории для этой сессии
                history = PlayerStatsHistory(
                    session_id=new_session.id,
                    player_id=player_stats.id,
                    player_name=player_name,
                    team=team,
                    kills=player_data.get("kills", 0),
                    accuracy=player_data.get("accuracy", 0),
                    headshot_rate=player_data.get("headshot_rate", 0),
                    damage=player_data.get("damage", 0)
                )
                db.add(history)
            
            await db.commit()
            return new_session.id
    
    async def create_session_table_embed(
        self,
        session: StatsSession,
        stats_data: List[Dict],
        team_name: str
    ) -> discord.Embed:
        """Создает embed с локальной таблицей для конкретной сессии"""
        embed = discord.Embed(
            title=f"📊 {session.session_name}",
            description=f"🏆 Семья: **{team_name}**",
            color=discord.Color.green(),
            timestamp=session.session_date
        )
        
        if not stats_data:
            embed.description += "\n\n❌ Нет данных"
            return embed
        
        # Создаем таблицу (сортировка уже по урону)
        table_text = "```\n"
        table_text += f"{'#':<3} {'Игрок':<15} {'💀':<4} {'🎯':<5} {'🎯HS':<5} {'💥 Урон':<8}\n"
        table_text += "-" * 50 + "\n"
        
        for i, player in enumerate(stats_data[:20], 1):  # Топ-20
            name = player['player_name'][:13]  # Обрезаем длинные имена
            table_text += f"{i:<3} {name:<15} {player['kills']:<4} "
            table_text += f"{player['accuracy']:<5} {player['headshot_rate']:<5} "
            table_text += f"{player['damage']:<8}\n"
        
        table_text += "```"
        
        embed.add_field(
            name="Результаты",
            value=table_text,
            inline=False
        )
        
        # Статистика сессии
        total_kills = sum(p['damage'] for p in stats_data)
        avg_damage = total_kills / len(stats_data) if stats_data else 0
        
        embed.add_field(
            name="📈 Статистика",
            value=f"👥 Игроков: {len(stats_data)}\n💥 Общий урон: {total_kills}\n📊 Средний урон: {avg_damage:.0f}",
            inline=True
        )
        
        embed.set_thumbnail(url=session.image_url)
        embed.set_footer(text=f"ID сессии: {session.id}")
        
        return embed
    
    async def create_overall_table_embed(self, guild_id: int) -> discord.Embed:
        """Создает embed с общей таблицей лидеров"""
        async with async_session() as db:
            # Получаем топ игроков по урону
            stmt = select(PlayerStats).where(
                PlayerStats.guild_id == guild_id
            ).order_by(desc(PlayerStats.total_damage)).limit(25)
            
            result = await db.execute(stmt)
            players = result.scalars().all()
            
            embed = discord.Embed(
                title="🏆 Общая таблица лидеров",
                description="Топ игроков по общему урону за все время",
                color=discord.Color.gold()
            )
            
            if not players:
                embed.description += "\n\n❌ Нет данных"
                return embed
            
            # Создаем таблицу
            table_text = "```\n"
            table_text += f"{'#':<3} {'Игрок':<15} {'🎮':<4} {'💀':<6} {'💥 Урон':<10} {'📊 Сред':<8}\n"
            table_text += "-" * 55 + "\n"
            
            medals = {1: "🥇", 2: "🥈", 3: "🥉"}
            
            for i, player in enumerate(players, 1):
                medal = medals.get(i, f"{i:2d}")
                name = player.player_name[:13]
                avg_damage = player.total_damage / player.sessions_played if player.sessions_played > 0 else 0
                
                table_text += f"{medal} {name:<15} {player.sessions_played:<4} "
                table_text += f"{player.total_kills:<6} {player.total_damage:<10} {avg_damage:<8.0f}\n"
            
            table_text += "```"
            
            embed.add_field(
                name="Рейтинг",
                value=table_text,
                inline=False
            )
            
            # Общая статистика
            total_players = len(players)
            total_sessions = sum(p.sessions_played for p in players)
            
            embed.add_field(
                name="📈 Общая статистика",
                value=f"👥 Всего игроков: {total_players}\n🎮 Всего сессий: {total_sessions}",
                inline=False
            )
            
            embed.set_footer(text="Обновляется автоматически после каждой сессии")
            embed.timestamp = datetime.utcnow()
            
            return embed
    
    async def send_tables_to_channels(
        self,
        guild: discord.Guild,
        session: StatsSession,
        stats_data: List[Dict],
        team_name: str
    ):
        """Отправляет локальную и общую таблицы в настроенные каналы"""
        async with async_session() as db:
            # Получаем настройки каналов
            stmt = select(ChannelSettings).where(
                and_(
                    ChannelSettings.guild_id == guild.id,
                    ChannelSettings.setting_type.in_(['stats_local_channel', 'stats_global_channel'])
                )
            )
            result = await db.execute(stmt)
            settings = result.scalars().all()
            
            local_channel_id = None
            global_channel_id = None
            
            for setting in settings:
                if setting.setting_type == 'stats_local_channel':
                    local_channel_id = setting.channel_id
                elif setting.setting_type == 'stats_global_channel':
                    global_channel_id = setting.channel_id
            
            # Отправляем локальную таблицу
            if local_channel_id:
                local_channel = guild.get_channel(local_channel_id)
                if local_channel:
                    try:
                        local_embed = await self.create_session_table_embed(
                            session, stats_data, team_name
                        )
                        await local_channel.send(embed=local_embed)
                    except Exception as e:
                        print(f"Error sending local table: {e}")
            
            # Отправляем/обновляем общую таблицу
            if global_channel_id:
                global_channel = guild.get_channel(global_channel_id)
                if global_channel:
                    try:
                        global_embed = await self.create_overall_table_embed(guild.id)
                        await global_channel.send(embed=global_embed)
                    except Exception as e:
                        print(f"Error sending global table: {e}")
    
    @app_commands.command(name="stats_upload", description="Загрузить статистику игроков со скриншота")
    async def stats_upload(self, interaction: discord.Interaction):
        """Загрузить статистику со скриншота"""
        modal = StatsUploadModal(self)
        await interaction.response.send_modal(modal)
    
    @app_commands.command(name="stats_view", description="Просмотреть статистику игрока")
    @app_commands.describe(player_name="Имя игрока (необязательно, по умолчанию - вы)")
    async def stats_view(self, interaction: discord.Interaction, player_name: Optional[str] = None):
        """Просмотр статистики игрока"""
        async with async_session() as db:
            if not player_name:
                # Показываем статистику вызвавшего команду
                player_name = interaction.user.name
            
            stmt = select(PlayerStats).where(
                and_(
                    PlayerStats.guild_id == interaction.guild_id,
                    PlayerStats.player_name.ilike(f"%{player_name}%")
                )
            )
            result = await db.execute(stmt)
            player_stats = result.scalar_one_or_none()
            
            if not player_stats:
                await interaction.response.send_message(
                    f"❌ Статистика для игрока `{player_name}` не найдена.",
                    ephemeral=True
                )
                return
            
            # Получаем историю последних 10 сессий
            stmt = select(PlayerStatsHistory).where(
                PlayerStatsHistory.player_id == player_stats.id
            ).order_by(desc(PlayerStatsHistory.created_at)).limit(10)
            result = await db.execute(stmt)
            history = result.scalars().all()
            
            # Создаем embed со статистикой
            embed = discord.Embed(
                title=f"📊 Статистика игрока: {player_stats.player_name}",
                color=discord.Color.blue(),
                timestamp=datetime.utcnow()
            )
            
            # Общая статистика
            avg_kills = player_stats.total_kills / player_stats.sessions_played if player_stats.sessions_played > 0 else 0
            avg_damage = player_stats.total_damage / player_stats.sessions_played if player_stats.sessions_played > 0 else 0
            
            embed.add_field(
                name="📈 Общая статистика",
                value=(
                    f"🎮 **Сыграно сессий:** {player_stats.sessions_played}\n"
                    f"💀 **Всего убийств:** {player_stats.total_kills}\n"
                    f"💥 **Всего урона:** {player_stats.total_damage}\n"
                    f"📊 **Среднее убийств/сессия:** {avg_kills:.1f}\n"
                    f"📊 **Средний урон/сессия:** {avg_damage:.0f}"
                ),
                inline=False
            )
            
            # Последние сессии
            if history:
                sessions_text = ""
                for h in history[:5]:
                    sessions_text += (
                        f"**{h.created_at.strftime('%d.%m %H:%M')}** - "
                        f"💀 {h.kills} | 🎯 {h.accuracy}% | 🎯 {h.headshot_rate}% HS | "
                        f"💥 {h.damage}\n"
                    )
                
                embed.add_field(
                    name="🕐 Последние сессии",
                    value=sessions_text or "Нет данных",
                    inline=False
                )
            
            if player_stats.last_seen:
                embed.set_footer(text=f"Последняя активность: {player_stats.last_seen.strftime('%d.%m.%Y %H:%M')}")
            
            await interaction.response.send_message(embed=embed, ephemeral=True)
    
    @app_commands.command(name="stats_leaderboard", description="Таблица лидеров")
    @app_commands.describe(
        sort_by="По какому параметру сортировать",
        limit="Количество игроков (по умолчанию: 10)"
    )
    @app_commands.choices(sort_by=[
        app_commands.Choice(name="💀 По убийствам", value="kills"),
        app_commands.Choice(name="💥 По урону", value="damage"),
        app_commands.Choice(name="🎮 По сессиям", value="sessions"),
    ])
    async def stats_leaderboard(
        self, 
        interaction: discord.Interaction,
        sort_by: str = "kills",
        limit: int = 10
    ):
        """Показать таблицу лидеров"""
        async with async_session() as db:
            # Определяем поле для сортировки
            order_field = {
                "kills": PlayerStats.total_kills,
                "damage": PlayerStats.total_damage,
                "sessions": PlayerStats.sessions_played
            }.get(sort_by, PlayerStats.total_kills)
            
            stmt = select(PlayerStats).where(
                PlayerStats.guild_id == interaction.guild_id
            ).order_by(desc(order_field)).limit(min(limit, 25))
            
            result = await db.execute(stmt)
            players = result.scalars().all()
            
            if not players:
                await interaction.response.send_message(
                    "📊 Статистика пока отсутствует. Загрузите первый скриншот командой `/stats_upload`!",
                    ephemeral=True
                )
                return
            
            # Создаем embed с таблицей лидеров
            sort_names = {
                "kills": "💀 Убийствам",
                "damage": "💥 Урону",
                "sessions": "🎮 Сессиям"
            }
            
            embed = discord.Embed(
                title=f"🏆 Таблица лидеров по {sort_names.get(sort_by, 'убийствам')}",
                color=discord.Color.gold(),
                timestamp=datetime.utcnow()
            )
            
            leaderboard_text = ""
            medals = ["🥇", "🥈", "🥉"]
            
            for i, player in enumerate(players, 1):
                medal = medals[i-1] if i <= 3 else f"`{i}.`"
                avg_kills = player.total_kills / player.sessions_played if player.sessions_played > 0 else 0
                avg_damage = player.total_damage / player.sessions_played if player.sessions_played > 0 else 0
                
                leaderboard_text += (
                    f"{medal} **{player.player_name}**\n"
                    f"     💀 {player.total_kills} | 💥 {player.total_damage} | "
                    f"🎮 {player.sessions_played} | "
                    f"📊 {avg_kills:.1f} K/G | {avg_damage:.0f} D/G\n"
                )
            
            embed.description = leaderboard_text
            embed.set_footer(text=f"Всего игроков: {len(players)}")
            
            await interaction.response.send_message(embed=embed)
    
    @app_commands.command(name="stats_sessions", description="Просмотреть список сессий статистики")
    @app_commands.describe(limit="Количество последних сессий (по умолчанию: 10)")
    async def stats_sessions(self, interaction: discord.Interaction, limit: int = 10):
        """Показать список загруженных сессий"""
        async with async_session() as db:
            stmt = select(StatsSession).where(
                StatsSession.guild_id == interaction.guild_id
            ).order_by(desc(StatsSession.session_date)).limit(min(limit, 25))
            
            result = await db.execute(stmt)
            sessions = result.scalars().all()
            
            if not sessions:
                await interaction.response.send_message(
                    "📊 Сессий пока нет. Загрузите первую статистику командой `/stats_upload`!",
                    ephemeral=True
                )
                return
            
            embed = discord.Embed(
                title="📋 История загруженных сессий",
                color=discord.Color.blue(),
                timestamp=datetime.utcnow()
            )
            
            sessions_text = ""
            for session in sessions:
                uploader = self.bot.get_user(session.uploaded_by)
                uploader_name = uploader.name if uploader else f"ID:{session.uploaded_by}"
                
                sessions_text += (
                    f"**#{session.id}** | {session.session_date.strftime('%d.%m.%Y %H:%M')}\n"
                    f"📝 {session.session_name}\n"
                    f"👥 Игроков: {session.total_players} | "
                    f"👤 Загрузил: {uploader_name}\n"
                )
                
                if session.notes:
                    sessions_text += f"💬 _{session.notes}_\n"
                
                sessions_text += "\n"
            
            embed.description = sessions_text
            embed.set_footer(text=f"Показано {len(sessions)} последних сессий")
            
            await interaction.response.send_message(embed=embed, ephemeral=True)
    
    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        """Обработка сообщений с изображениями для загрузки статистики"""
        # Игнорируем сообщения от ботов
        if message.author.bot:
            return
        
        # Проверяем, ожидает ли пользователь загрузки статистики
        if message.author.id not in self.pending_sessions:
            return
        
        # Проверяем наличие вложений с изображениями
        if not message.attachments:
            return
        
        image_attachment = None
        for attachment in message.attachments:
            if attachment.content_type and attachment.content_type.startswith("image/"):
                image_attachment = attachment
                break
        
        if not image_attachment:
            await message.reply("❌ Пожалуйста, прикрепите изображение!")
            return
        
        # Получаем данные сессии
        session_data = self.pending_sessions.pop(message.author.id)
        
        # Получаем целевую команду из данных сессии
        target_team = session_data.get("team_name")
        
        # Отправляем сообщение о начале обработки
        processing_msg = await message.reply(
            f"⏳ Обрабатываю скриншот для семьи **{target_team}**...\n"
            "Пожалуйста подождите..."
        )
        
        try:
            # Парсим статистику из изображения с помощью Tesseract OCR
            stats_data, team_name = await self.parse_stats_from_image(image_attachment.url, target_team)
            
            if not stats_data:
                await processing_msg.edit(
                    content="❌ Не удалось распознать данные со скриншота.\n\n"
                            "Попробуйте:\n"
                            "• Загрузить изображение лучшего качества\n"
                            "• Убедиться, что таблица статистики четко видна\n"
                            "• Проверить, что скриншот содержит колонки: Имя, Убийства, Точность, Хедшоты, Урон"
                )
                return
            
            # Сохраняем в базу данных
            session_id = await self.save_stats_to_db(
                guild_id=message.guild.id,
                user_id=message.author.id,
                session_name=session_data["session_name"],
                stats_data=stats_data,
                image_url=image_attachment.url,
                notes=session_data.get("notes")
            )
            
            # Получаем сессию из БД
            async with async_session() as db:
                stmt = select(StatsSession).where(StatsSession.id == session_id)
                result = await db.execute(stmt)
                session = result.scalar_one()
                
                # Отправляем таблицы в настроенные каналы
                await self.send_tables_to_channels(
                    message.guild,
                    session,
                    stats_data,
                    team_name
                )
            
            # Создаем embed с результатом
            embed = discord.Embed(
                title="✅ Статистика успешно загружена!",
                description=f"**Сессия:** {session_data['session_name']}\n**ID:** #{session_id}",
                color=discord.Color.green(),
                timestamp=datetime.utcnow()
            )
            
            embed.add_field(
                name="📊 Обработано",
                value=f"👥 Игроков: {len(stats_data)}\n🎮 Сессия сохранена в базу данных",
                inline=False
            )
            
            if stats_data:
                players_list = "\n".join([
                    f"• {p['player_name']} - 💀 {p['kills']} | 💥 {p['damage']}"
                    for p in stats_data[:5]
                ])
                if len(stats_data) > 5:
                    players_list += f"\n... и ещё {len(stats_data) - 5}"
                
                embed.add_field(
                    name="👥 Игроки",
                    value=players_list,
                    inline=False
                )
            
            embed.set_thumbnail(url=image_attachment.url)
            embed.set_footer(text=f"Загрузил: {message.author.name}")
            
            await processing_msg.edit(content=None, embed=embed)
            
        except Exception as e:
            await processing_msg.edit(
                content=f"❌ Ошибка при обработке изображения: {str(e)}\n\n"
                        f"Попробуйте загрузить изображение лучшего качества."
            )


async def setup(bot: commands.Bot):
    await bot.add_cog(StatsTracker(bot))
