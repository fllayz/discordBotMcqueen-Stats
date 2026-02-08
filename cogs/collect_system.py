import asyncio
import json
from datetime import datetime, timedelta
from typing import Dict, List, Optional

import discord
from discord import app_commands
from discord.ext import commands, tasks
from sqlalchemy import select, and_, or_

from database.session import async_session
from database.models import Gathering, GatheringParticipant, GatheringTemplate


# Категории сборов
CATEGORIES = [
    ("raid", "🏰 Рейд"),
    ("pvp", "⚔️ PvP"),
    ("event", "🎉 Событие"),
    ("dungeon", "🗝️ Подземелье"),
    ("quest", "📜 Квест"),
    ("farm", "🌾 Фарм"),
    ("custom", "✨ Другое"),
]

GATHERING_TYPES = {
    "standard": "✅ Стандартный сбор",
    "timed": "⏰ Сбор с таймером",
    "limited": "👥 Сбор с лимитом",
    "role_required": "🎯 Требуются роли",
    "recurring": "🔄 Регулярный",
    "private": "🔒 Приватный",
}


class GatheringCreateModal(discord.ui.Modal, title="Создание сбора"):
    """Модальное окно для создания сбора - шаг 1"""
    
    title_input = discord.ui.TextInput(
        label="Название сбора",
        placeholder="Например: Рейд на босса",
        required=True,
        max_length=255,
    )
    
    description_input = discord.ui.TextInput(
        label="Описание",
        style=discord.TextStyle.paragraph,
        placeholder="Подробное описание сбора...",
        required=False,
        max_length=2000,
    )
    
    max_participants_input = discord.ui.TextInput(
        label="Максимум участников (пусто = без лимита)",
        placeholder="10",
        required=False,
        max_length=3,
    )
    
    def __init__(self, cog: "CollectSystem"):
        super().__init__()
        self.cog = cog
        self.gathering_data = {}
    
    async def on_submit(self, interaction: discord.Interaction):
        # Сохраняем данные
        self.gathering_data["title"] = self.title_input.value
        self.gathering_data["description"] = self.description_input.value or None
        
        # Парсим максимум участников
        max_participants = None
        if self.max_participants_input.value:
            try:
                max_participants = int(self.max_participants_input.value)
                if max_participants < 1:
                    max_participants = None
            except ValueError:
                max_participants = None
        
        self.gathering_data["max_participants"] = max_participants
        
        # Показываем меню выбора категории и типа
        view = GatheringSetupView(self.cog, self.gathering_data)
        await interaction.response.send_message(
            "**Настройка сбора**\n\nВыберите категорию и тип сбора:",
            view=view,
            ephemeral=True
        )


class GatheringSetupView(discord.ui.View):
    """View для настройки категории и типа сбора"""
    
    def __init__(self, cog: "CollectSystem", gathering_data: dict):
        super().__init__(timeout=300)
        self.cog = cog
        self.gathering_data = gathering_data
        
        # Добавляем селект для категории
        category_options = [
            discord.SelectOption(label=label, value=value, emoji=label.split()[0])
            for value, label in CATEGORIES
        ]
        self.category_select = discord.ui.Select(
            placeholder="Выберите категорию",
            options=category_options,
            custom_id="category_select"
        )
        self.category_select.callback = self.category_callback
        self.add_item(self.category_select)
        
        # Добавляем селект для типа
        type_options = [
            discord.SelectOption(label=label, value=value)
            for value, label in GATHERING_TYPES.items()
        ]
        self.type_select = discord.ui.Select(
            placeholder="Выберите тип сбора",
            options=type_options,
            custom_id="type_select"
        )
        self.type_select.callback = self.type_callback
        self.add_item(self.type_select)
    
    async def category_callback(self, interaction: discord.Interaction):
        self.gathering_data["category"] = self.category_select.values[0]
        await interaction.response.defer()
    
    async def type_callback(self, interaction: discord.Interaction):
        self.gathering_data["gathering_type"] = self.type_select.values[0]
        await interaction.response.defer()
    
    @discord.ui.button(label="Продолжить", style=discord.ButtonStyle.primary, row=2)
    async def continue_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if "category" not in self.gathering_data:
            await interaction.response.send_message("Выберите категорию!", ephemeral=True)
            return
        
        if "gathering_type" not in self.gathering_data:
            await interaction.response.send_message("Выберите тип сбора!", ephemeral=True)
            return
        
        # Показываем финальное меню настроек
        view = GatheringFinalSetupView(self.cog, self.gathering_data)
        await interaction.response.edit_message(
            content="**Дополнительные настройки**\n\nНастройте дополнительные параметры:",
            view=view
        )
    
    @discord.ui.button(label="Отмена", style=discord.ButtonStyle.danger, row=2)
    async def cancel_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content="Создание сбора отменено.", view=None)
        self.stop()


class GatheringFinalSetupView(discord.ui.View):
    """View для финальной настройки сбора"""
    
    def __init__(self, cog: "CollectSystem", gathering_data: dict):
        super().__init__(timeout=300)
        self.cog = cog
        self.gathering_data = gathering_data
        self.gathering_data.setdefault("notification_enabled", True)
        self.gathering_data.setdefault("is_private", False)
    
    @discord.ui.button(label="🔔 Уведомления: ВКЛ", style=discord.ButtonStyle.green, custom_id="toggle_notif")
    async def toggle_notifications(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.gathering_data["notification_enabled"] = not self.gathering_data.get("notification_enabled", True)
        
        if self.gathering_data["notification_enabled"]:
            button.label = "🔔 Уведомления: ВКЛ"
            button.style = discord.ButtonStyle.green
        else:
            button.label = "🔕 Уведомления: ВЫКЛ"
            button.style = discord.ButtonStyle.gray
        
        await interaction.response.edit_message(view=self)
    
    @discord.ui.button(label="🌐 Публичный", style=discord.ButtonStyle.green, custom_id="toggle_private")
    async def toggle_private(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.gathering_data["is_private"] = not self.gathering_data.get("is_private", False)
        
        if self.gathering_data["is_private"]:
            button.label = "🔒 Приватный"
            button.style = discord.ButtonStyle.gray
        else:
            button.label = "🌐 Публичный"
            button.style = discord.ButtonStyle.green
        
        await interaction.response.edit_message(view=self)
    
    @discord.ui.button(label="📅 Установить дату начала", style=discord.ButtonStyle.secondary, custom_id="set_start_time", row=1)
    async def set_start_time(self, interaction: discord.Interaction, button: discord.ui.Button):
        modal = TimeSetupModal("Дата начала", "start_time")
        await interaction.response.send_modal(modal)
        await modal.wait()
        
        if modal.result_time:
            self.gathering_data["start_time"] = modal.result_time
            button.label = f"📅 Начало: {modal.result_time.strftime('%d.%m %H:%M')}"
            button.style = discord.ButtonStyle.primary
            await interaction.edit_original_response(view=self)
    
    @discord.ui.button(label="⏰ Авто-закрытие", style=discord.ButtonStyle.secondary, custom_id="set_auto_close", row=1)
    async def set_auto_close(self, interaction: discord.Interaction, button: discord.ui.Button):
        modal = TimeSetupModal("Авто-закрытие", "auto_close_at")
        await interaction.response.send_modal(modal)
        await modal.wait()
        
        if modal.result_time:
            self.gathering_data["auto_close_at"] = modal.result_time
            button.label = f"⏰ Закрытие: {modal.result_time.strftime('%d.%m %H:%M')}"
            button.style = discord.ButtonStyle.primary
            await interaction.edit_original_response(view=self)
    
    @discord.ui.button(label="✅ Создать сбор", style=discord.ButtonStyle.success, row=2)
    async def create_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()
        
        # Создаем сбор в базе данных
        async with async_session() as db:
            new_gathering = Gathering(
                guild_id=interaction.guild_id,
                creator_id=interaction.user.id,
                title=self.gathering_data["title"],
                description=self.gathering_data.get("description"),
                category=self.gathering_data.get("category", "custom"),
                gathering_type=self.gathering_data.get("gathering_type", "standard"),
                max_participants=self.gathering_data.get("max_participants"),
                start_time=self.gathering_data.get("start_time"),
                auto_close_at=self.gathering_data.get("auto_close_at"),
                notification_enabled=self.gathering_data.get("notification_enabled", True),
                is_private=self.gathering_data.get("is_private", False),
                status="active",
            )
            
            db.add(new_gathering)
            await db.commit()
            await db.refresh(new_gathering)
            
            # Отправляем панель сбора в канал
            channel = interaction.channel
            embed, view = await self.cog.create_gathering_embed(new_gathering, db)
            
            message = await channel.send(embed=embed, view=view)
            
            # Сохраняем ID сообщения
            new_gathering.message_id = message.id
            new_gathering.channel_id = channel.id
            await db.commit()
        
        await interaction.edit_original_response(
            content=f"✅ Сбор **{self.gathering_data['title']}** успешно создан!",
            view=None
        )
        self.stop()
    
    @discord.ui.button(label="❌ Отмена", style=discord.ButtonStyle.danger, row=2)
    async def cancel_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content="Создание сбора отменено.", view=None)
        self.stop()


class TimeSetupModal(discord.ui.Modal, title="Установка времени"):
    """Модальное окно для установки времени"""
    
    time_input = discord.ui.TextInput(
        label="Введите дату и время",
        placeholder="Формат: ДД.ММ.ГГГГ ЧЧ:ММ или ЧЧ:ММ (сегодня)",
        required=True,
        max_length=20,
    )
    
    def __init__(self, title: str, field_name: str):
        super().__init__(title=title)
        self.field_name = field_name
        self.result_time = None
    
    async def on_submit(self, interaction: discord.Interaction):
        try:
            time_str = self.time_input.value.strip()
            
            # Попытка парсинга различных форматов
            if " " in time_str:
                # Формат: ДД.ММ.ГГГГ ЧЧ:ММ
                self.result_time = datetime.strptime(time_str, "%d.%m.%Y %H:%M")
            else:
                # Формат: ЧЧ:ММ (сегодня)
                time_parts = datetime.strptime(time_str, "%H:%M")
                now = datetime.now()
                self.result_time = now.replace(
                    hour=time_parts.hour,
                    minute=time_parts.minute,
                    second=0,
                    microsecond=0
                )
                # Если время уже прошло, берем завтрашний день
                if self.result_time < now:
                    self.result_time += timedelta(days=1)
            
            await interaction.response.defer()
        except ValueError:
            await interaction.response.send_message(
                "❌ Неверный формат времени! Используйте: `ДД.ММ.ГГГГ ЧЧ:ММ` или `ЧЧ:ММ`",
                ephemeral=True
            )


class GatheringParticipantView(discord.ui.View):
    """View с кнопками для участников сбора"""
    
    def __init__(self, gathering_id: int, cog: "CollectSystem"):
        super().__init__(timeout=None)
        self.gathering_id = gathering_id
        self.cog = cog
        
        # Устанавливаем custom_id для persistence
        self.join_button.custom_id = f"gather_join_{gathering_id}"
        self.reserve_button.custom_id = f"gather_reserve_{gathering_id}"
        self.leave_button.custom_id = f"gather_leave_{gathering_id}"
    
    @discord.ui.button(label="➕ Присоединиться", style=discord.ButtonStyle.success, custom_id="join")
    async def join_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.cog.handle_join(interaction, self.gathering_id)
    
    @discord.ui.button(label="📋 Резерв", style=discord.ButtonStyle.secondary, custom_id="reserve")
    async def reserve_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.cog.handle_reserve(interaction, self.gathering_id)
    
    @discord.ui.button(label="➖ Выйти", style=discord.ButtonStyle.danger, custom_id="leave")
    async def leave_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.cog.handle_leave(interaction, self.gathering_id)


class CollectSystem(commands.Cog):
    """Система сборов для организации событий"""
    
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.cleanup_task.start()
        self.reminder_task.start()
    
    def cog_unload(self):
        self.cleanup_task.cancel()
        self.reminder_task.cancel()
    
    async def create_gathering_embed(self, gathering: Gathering, db) -> tuple:
        """Создает embed для сбора"""
        
        # Получаем участников
        stmt = select(GatheringParticipant).where(
            GatheringParticipant.gathering_id == gathering.id
        )
        result = await db.execute(stmt)
        participants = result.scalars().all()
        
        # Разделяем на основных и резерв
        joined = [p for p in participants if p.status == "joined"]
        reserve = [p for p in participants if p.status == "reserve"]
        
        # Определяем цвет и эмодзи по категории
        category_emoji = dict(CATEGORIES).get(gathering.category, "✨")
        
        color_map = {
            "raid": discord.Color.red(),
            "pvp": discord.Color.orange(),
            "event": discord.Color.gold(),
            "dungeon": discord.Color.purple(),
            "quest": discord.Color.blue(),
            "farm": discord.Color.green(),
            "custom": discord.Color.blurple(),
        }
        color = color_map.get(gathering.category, discord.Color.blurple())
        
        # Создаем embed
        embed = discord.Embed(
            title=f"{category_emoji} {gathering.title}",
            description=gathering.description or "Описание отсутствует",
            color=color,
            timestamp=gathering.created_at
        )
        
        # Информация о сборе
        type_label = GATHERING_TYPES.get(gathering.gathering_type, "Стандартный")
        embed.add_field(name="Тип", value=type_label, inline=True)
        
        # Участники
        if gathering.max_participants:
            participants_text = f"{len(joined)}/{gathering.max_participants}"
            if len(joined) >= gathering.max_participants:
                participants_text += " ✅ (ЗАПОЛНЕН)"
        else:
            participants_text = f"{len(joined)} (без лимита)"
        
        embed.add_field(name="Участники", value=participants_text, inline=True)
        
        # Статус
        status_emoji = {
            "active": "🟢 Активен",
            "full": "🔴 Заполнен",
            "closed": "⚫ Закрыт",
        }
        embed.add_field(name="Статус", value=status_emoji.get(gathering.status, "❓"), inline=True)
        
        # Время начала
        if gathering.start_time:
            start_str = f"<t:{int(gathering.start_time.timestamp())}:F>"
            embed.add_field(name="📅 Начало", value=start_str, inline=False)
        
        # Список участников
        if joined:
            joined_list = "\n".join([f"<@{p.user_id}>" for p in joined[:20]])
            if len(joined) > 20:
                joined_list += f"\n... и ещё {len(joined) - 20}"
            embed.add_field(name=f"👥 Основной состав ({len(joined)})", value=joined_list, inline=False)
        
        # Резерв
        if reserve:
            reserve_list = "\n".join([f"<@{p.user_id}>" for p in reserve[:10]])
            if len(reserve) > 10:
                reserve_list += f"\n... и ещё {len(reserve) - 10}"
            embed.add_field(name=f"📋 Резерв ({len(reserve)})", value=reserve_list, inline=False)
        
        # Создатель
        embed.set_footer(text=f"ID: {gathering.id} • Создатель: {gathering.creator_id}")
        
        # View с кнопками
        view = GatheringParticipantView(gathering.id, self)
        
        return embed, view
    
    async def handle_join(self, interaction: discord.Interaction, gathering_id: int):
        """Обработка присоединения к сбору"""
        async with async_session() as db:
            # Получаем сбор
            stmt = select(Gathering).where(Gathering.id == gathering_id)
            result = await db.execute(stmt)
            gathering = result.scalar_one_or_none()
            
            if not gathering:
                await interaction.response.send_message("❌ Сбор не найден!", ephemeral=True)
                return
            
            if gathering.status == "closed":
                await interaction.response.send_message("❌ Сбор закрыт!", ephemeral=True)
                return
            
            # Проверяем, не участвует ли уже
            stmt = select(GatheringParticipant).where(
                and_(
                    GatheringParticipant.gathering_id == gathering_id,
                    GatheringParticipant.user_id == interaction.user.id
                )
            )
            result = await db.execute(stmt)
            existing = result.scalar_one_or_none()
            
            if existing and existing.status == "joined":
                await interaction.response.send_message("ℹ️ Вы уже в основном составе!", ephemeral=True)
                return
            
            # Проверяем лимит
            if gathering.max_participants:
                stmt = select(GatheringParticipant).where(
                    and_(
                        GatheringParticipant.gathering_id == gathering_id,
                        GatheringParticipant.status == "joined"
                    )
                )
                result = await db.execute(stmt)
                current_count = len(result.scalars().all())
                
                if current_count >= gathering.max_participants:
                    await interaction.response.send_message(
                        "❌ Сбор заполнен! Попробуйте записаться в резерв.",
                        ephemeral=True
                    )
                    return
            
            # Проверяем требования по ролям
            if gathering.required_role_ids:
                try:
                    required_roles = json.loads(gathering.required_role_ids)
                    user_role_ids = [role.id for role in interaction.user.roles]
                    
                    if not any(role_id in user_role_ids for role_id in required_roles):
                        await interaction.response.send_message(
                            "❌ У вас нет необходимых ролей для участия в этом сборе!",
                            ephemeral=True
                        )
                        return
                except:
                    pass
            
            # Добавляем или обновляем участника
            if existing:
                existing.status = "joined"
                existing.joined_at = datetime.utcnow()
                existing.left_at = None
            else:
                new_participant = GatheringParticipant(
                    gathering_id=gathering_id,
                    user_id=interaction.user.id,
                    status="joined"
                )
                db.add(new_participant)
            
            await db.commit()
            
            # Обновляем embed
            await self.update_gathering_message(gathering, db)
            
            await interaction.response.send_message("✅ Вы присоединились к сбору!", ephemeral=True)
    
    async def handle_reserve(self, interaction: discord.Interaction, gathering_id: int):
        """Обработка записи в резерв"""
        async with async_session() as db:
            # Получаем сбор
            stmt = select(Gathering).where(Gathering.id == gathering_id)
            result = await db.execute(stmt)
            gathering = result.scalar_one_or_none()
            
            if not gathering:
                await interaction.response.send_message("❌ Сбор не найден!", ephemeral=True)
                return
            
            if gathering.status == "closed":
                await interaction.response.send_message("❌ Сбор закрыт!", ephemeral=True)
                return
            
            # Проверяем участие
            stmt = select(GatheringParticipant).where(
                and_(
                    GatheringParticipant.gathering_id == gathering_id,
                    GatheringParticipant.user_id == interaction.user.id
                )
            )
            result = await db.execute(stmt)
            existing = result.scalar_one_or_none()
            
            if existing and existing.status == "reserve":
                await interaction.response.send_message("ℹ️ Вы уже в резерве!", ephemeral=True)
                return
            
            # Добавляем или обновляем
            if existing:
                existing.status = "reserve"
                existing.joined_at = datetime.utcnow()
                existing.left_at = None
            else:
                new_participant = GatheringParticipant(
                    gathering_id=gathering_id,
                    user_id=interaction.user.id,
                    status="reserve"
                )
                db.add(new_participant)
            
            await db.commit()
            
            # Обновляем embed
            await self.update_gathering_message(gathering, db)
            
            await interaction.response.send_message("✅ Вы добавлены в резерв!", ephemeral=True)
    
    async def handle_leave(self, interaction: discord.Interaction, gathering_id: int):
        """Обработка выхода из сбора"""
        async with async_session() as db:
            # Получаем сбор
            stmt = select(Gathering).where(Gathering.id == gathering_id)
            result = await db.execute(stmt)
            gathering = result.scalar_one_or_none()
            
            if not gathering:
                await interaction.response.send_message("❌ Сбор не найден!", ephemeral=True)
                return
            
            # Ищем участника
            stmt = select(GatheringParticipant).where(
                and_(
                    GatheringParticipant.gathering_id == gathering_id,
                    GatheringParticipant.user_id == interaction.user.id
                )
            )
            result = await db.execute(stmt)
            participant = result.scalar_one_or_none()
            
            if not participant or participant.status == "left":
                await interaction.response.send_message("ℹ️ Вы не участвуете в этом сборе!", ephemeral=True)
                return
            
            # Удаляем участника
            await db.delete(participant)
            await db.commit()
            
            # Обновляем embed
            await self.update_gathering_message(gathering, db)
            
            await interaction.response.send_message("✅ Вы вышли из сбора!", ephemeral=True)
    
    async def update_gathering_message(self, gathering: Gathering, db):
        """Обновляет сообщение сбора"""
        if not gathering.message_id or not gathering.channel_id:
            return
        
        try:
            channel = self.bot.get_channel(gathering.channel_id)
            if not channel:
                return
            
            message = await channel.fetch_message(gathering.message_id)
            embed, view = await self.create_gathering_embed(gathering, db)
            await message.edit(embed=embed, view=view)
        except:
            pass
    
    @app_commands.command(name="collect", description="Управление системой сборов")
    @app_commands.describe(action="Действие: create, list, close, stats")
    async def collect_command(self, interaction: discord.Interaction, action: str):
        """Главная команда для работы со сборами"""
        
        if action == "create":
            # Открываем модальное окно создания
            modal = GatheringCreateModal(self)
            await interaction.response.send_modal(modal)
        
        elif action == "list":
            # Показываем активные сборы
            await self.list_gatherings(interaction)
        
        elif action == "my":
            # Показываем сборы пользователя
            await self.my_gatherings(interaction)
        
        else:
            await interaction.response.send_message(
                "❌ Неизвестное действие! Используйте: `create`, `list`, `my`",
                ephemeral=True
            )
    
    async def list_gatherings(self, interaction: discord.Interaction):
        """Показывает список активных сборов"""
        async with async_session() as db:
            stmt = select(Gathering).where(
                and_(
                    Gathering.guild_id == interaction.guild_id,
                    Gathering.status == "active"
                )
            ).order_by(Gathering.created_at.desc())
            
            result = await db.execute(stmt)
            gatherings = result.scalars().all()
            
            if not gatherings:
                await interaction.response.send_message(
                    "📭 Нет активных сборов на сервере.",
                    ephemeral=True
                )
                return
            
            embed = discord.Embed(
                title="📋 Активные сборы",
                color=discord.Color.blue()
            )
            
            for g in gatherings[:10]:
                # Получаем количество участников
                stmt = select(GatheringParticipant).where(
                    and_(
                        GatheringParticipant.gathering_id == g.id,
                        GatheringParticipant.status == "joined"
                    )
                )
                result = await db.execute(stmt)
                count = len(result.scalars().all())
                
                category_emoji = dict(CATEGORIES).get(g.category, "✨")
                
                if g.max_participants:
                    participants_text = f"{count}/{g.max_participants}"
                else:
                    participants_text = str(count)
                
                embed.add_field(
                    name=f"{category_emoji} {g.title}",
                    value=f"ID: `{g.id}` | Участников: {participants_text}",
                    inline=False
                )
            
            await interaction.response.send_message(embed=embed, ephemeral=True)
    
    async def my_gatherings(self, interaction: discord.Interaction):
        """Показывает сборы, в которых участвует пользователь"""
        async with async_session() as db:
            stmt = select(Gathering).join(GatheringParticipant).where(
                and_(
                    GatheringParticipant.user_id == interaction.user.id,
                    Gathering.status == "active",
                    or_(
                        GatheringParticipant.status == "joined",
                        GatheringParticipant.status == "reserve"
                    )
                )
            )
            
            result = await db.execute(stmt)
            gatherings = result.scalars().all()
            
            if not gatherings:
                await interaction.response.send_message(
                    "📭 Вы не участвуете ни в одном активном сборе.",
                    ephemeral=True
                )
                return
            
            embed = discord.Embed(
                title="📋 Ваши активные сборы",
                color=discord.Color.green()
            )
            
            for g in gatherings:
                # Получаем статус участия
                stmt = select(GatheringParticipant).where(
                    and_(
                        GatheringParticipant.gathering_id == g.id,
                        GatheringParticipant.user_id == interaction.user.id
                    )
                )
                result = await db.execute(stmt)
                participant = result.scalar_one_or_none()
                
                status_emoji = "✅" if participant.status == "joined" else "📋"
                status_text = "Основной состав" if participant.status == "joined" else "Резерв"
                
                category_emoji = dict(CATEGORIES).get(g.category, "✨")
                
                embed.add_field(
                    name=f"{category_emoji} {g.title}",
                    value=f"ID: `{g.id}` | Статус: {status_emoji} {status_text}",
                    inline=False
                )
            
            await interaction.response.send_message(embed=embed, ephemeral=True)
    
    @tasks.loop(minutes=10)
    async def cleanup_task(self):
        """Фоновая задача для очистки устаревших сборов"""
        async with async_session() as db:
            now = datetime.utcnow()
            
            # Закрываем сборы с истекшим временем авто-закрытия
            stmt = select(Gathering).where(
                and_(
                    Gathering.status == "active",
                    Gathering.auto_close_at.isnot(None),
                    Gathering.auto_close_at < now
                )
            )
            result = await db.execute(stmt)
            expired_gatherings = result.scalars().all()
            
            for gathering in expired_gatherings:
                gathering.status = "closed"
                gathering.closed_at = now
                
                # Обновляем сообщение
                await self.update_gathering_message(gathering, db)
            
            if expired_gatherings:
                await db.commit()
            
            # Удаляем старые закрытые сборы (старше 7 дней)
            delete_threshold = now - timedelta(days=7)
            stmt = select(Gathering).where(
                and_(
                    Gathering.status == "closed",
                    Gathering.closed_at < delete_threshold
                )
            )
            result = await db.execute(stmt)
            old_gatherings = result.scalars().all()
            
            for gathering in old_gatherings:
                await db.delete(gathering)
            
            if old_gatherings:
                await db.commit()
    
    @tasks.loop(minutes=5)
    async def reminder_task(self):
        """Фоновая задача для отправки напоминаний"""
        async with async_session() as db:
            now = datetime.utcnow()
            reminder_time = now + timedelta(hours=1)
            
            # Ищем сборы, которые начинаются через час
            stmt = select(Gathering).where(
                and_(
                    Gathering.status == "active",
                    Gathering.notification_enabled == True,
                    Gathering.start_time.isnot(None),
                    Gathering.start_time > now,
                    Gathering.start_time <= reminder_time
                )
            )
            result = await db.execute(stmt)
            upcoming_gatherings = result.scalars().all()
            
            for gathering in upcoming_gatherings:
                if not gathering.channel_id:
                    continue
                
                # Получаем участников
                stmt = select(GatheringParticipant).where(
                    and_(
                        GatheringParticipant.gathering_id == gathering.id,
                        GatheringParticipant.status == "joined"
                    )
                )
                result = await db.execute(stmt)
                participants = result.scalars().all()
                
                if not participants:
                    continue
                
                try:
                    channel = self.bot.get_channel(gathering.channel_id)
                    if channel:
                        mentions = " ".join([f"<@{p.user_id}>" for p in participants])
                        await channel.send(
                            f"🔔 **Напоминание!**\n\n"
                            f"Сбор **{gathering.title}** начинается через час!\n\n"
                            f"Участники: {mentions}"
                        )
                        
                        # Отключаем уведомления для этого сбора
                        gathering.notification_enabled = False
                        await db.commit()
                except:
                    pass


async def setup(bot: commands.Bot):
    await bot.add_cog(CollectSystem(bot))
