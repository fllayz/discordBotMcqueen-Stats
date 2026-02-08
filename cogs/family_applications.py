import asyncio
import json
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import discord
from discord import app_commands
from discord.ext import commands, tasks
from sqlalchemy import select

from database.session import async_session
from database.models import FamilyApplication


QUESTIONS: List[str] = [
    "1️⃣ Напиши свой **возраст**.",
    "2️⃣ Расскажи кратко о своём **опыте на RP серверах, в каких семьях вы были**.",  
    "3️⃣ Почему именно **наша семья**? Напиши мотивацию.",
    "4️⃣ Отправь сюда **важные ссылки**: на соцсети / Discord / видео /."
]


@dataclass
class ApplicationSession:
    guild_id: int
    user_id: int
    step_index: int = 0
    answers: Dict[str, str] = field(default_factory=dict)


class FamilyApplyView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="📮 Подать заявку в семью", style=discord.ButtonStyle.primary, custom_id="family_apply")
    async def apply_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        """Старт диалога в ЛС."""
        cog: "FamilyApplications" = interaction.client.get_cog("FamilyApplications")  # type: ignore
        if not cog:
            await interaction.response.send_message(
                "Сервис заявок временно недоступен. Попробуйте позже.", ephemeral=True
            )
            return

        try:
            dm = await interaction.user.create_dm()
        except discord.Forbidden:
            await interaction.response.send_message(
                "Не удалось отправить сообщение в ЛС. Разреши личные сообщения от участников сервера.",
                ephemeral=True,
            )
            return

        # создаём/перезаписываем сессию
        cog.sessions[interaction.user.id] = ApplicationSession(
            guild_id=interaction.guild_id or 0,
            user_id=interaction.user.id,
        )

        await dm.send(
            "👋 Привет! Сейчас я задам несколько вопросов для заявки в семью.\n"
            "Отвечай **одним сообщением на каждый вопрос**.\n\n" + QUESTIONS[0]
        )
        await interaction.response.send_message(
            "Я написал тебе в ЛС. Ответь там на вопросы по очереди 👇", ephemeral=True
        )


class FamilyApplications(commands.Cog):
    """Панель заявок в семью + диалог в ЛС и сохранение в БД."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        # user_id -> session
        self.sessions: Dict[int, ApplicationSession] = {}
        # Словарь для хранения настроек ролей для каждой гильдии
        # guild_id -> {'add_role_id': role_id, 'remove_role_id': role_id}
        self.role_settings: Dict[int, Dict[str, int]] = {}
        # Словарь для хранения настроек каналов для логирования
        # guild_id -> {'approved_channel_id': channel_id, 'rejected_channel_id': channel_id}
        self.log_channels: Dict[int, Dict[str, int]] = {}
        # Загружаем настройки каналов из базы данных позже, когда бот будет готов
        self._initial_data_loaded = False

    async def cog_load(self) -> None:
        # Загружаем настройки каналов из базы данных при загрузке cog
        await self.load_log_channels_from_db()
        self._initial_data_loaded = True
        # Список сообщений панелей для обновления
        self.review_panels = []
        # Запуск задачи обновления счетчика
        self.update_counter_loop.start()

    def cog_unload(self):
        self.update_counter_loop.cancel()

    @tasks.loop(seconds=10)
    async def update_counter_loop(self):
        """Цикл обновления количества заявок в панелях"""
        for panel_info in self.review_panels:
            try:
                channel_id = panel_info['channel_id']
                message_id = panel_info['message_id']
                guild_id = panel_info['guild_id']
                
                channel = self.bot.get_channel(channel_id)
                if not channel:
                    channel = await self.bot.fetch_channel(channel_id)
                
                message = await channel.fetch_message(message_id)
                
                # Получаем новое количество заявок
                pending_count = await self._get_pending_applications_count(guild_id)
                
                # Создаем новое embed с обновленным количеством
                embed = discord.Embed(
                    title="Проверка заявок в семью",
                    description=(
                        f"Нажмите кнопку ниже, чтобы посмотреть следующую **ожидающую** заявку.\n"
                        f"Бот покажет её вам с кнопками **Одобрить / Отклонить**.\n\n"
                        f"**Всего ожидающих заявок:** {pending_count}"
                    ),
                    colour=discord.Colour.blue(),
                )
                
                # Обновляем сообщение
                await message.edit(embed=embed)
                
            except discord.NotFound:
                # Если сообщение или канал не найден, удаляем из списка
                self.review_panels.remove(panel_info)
            except Exception as e:
                print(f"Ошибка при обновлении панели: {e}")

    @app_commands.command(name="setup_family_roles", description="Настроить роли для заявок (при одобрении)")
    @app_commands.describe(add_role_id="ID роли, которую нужно выдать при одобрении заявки", 
                          remove_role_id="ID роли, которую нужно забрать при одобрении заявки")
    @app_commands.default_permissions(administrator=True)
    async def setup_family_roles(self, interaction: discord.Interaction, add_role_id: str, remove_role_id: str):
        """Настроить ID ролей, которые будут добавляться/удаляться при одобрении заявки"""
        try:
            add_role_id_int = int(add_role_id)
            remove_role_id_int = int(remove_role_id)
            
            guild_id = interaction.guild_id
            if guild_id not in self.role_settings:
                self.role_settings[guild_id] = {}
            
            self.role_settings[guild_id]['add_role_id'] = add_role_id_int
            self.role_settings[guild_id]['remove_role_id'] = remove_role_id_int
            
            await interaction.response.send_message(
                f"Настройки ролей для заявок обновлены!\n"
                f"Роль для выдачи: {add_role_id_int}\n"
                f"Роль для удаления: {remove_role_id_int}", 
                ephemeral=True
            )
        except ValueError:
            await interaction.response.send_message(
                "Ошибка: ID ролей должны быть числовыми значениями", 
                ephemeral=True
            )

    # Дублирующая текстовая команда на префиксе
    @commands.command(name="setup_family_roles")
    @commands.has_permissions(manage_guild=True)
    async def setup_family_roles_prefix(self, ctx: commands.Context, add_role_id: str, remove_role_id: str):
        """Текстовая команда !setup_family_roles с тем же поведением."""
        try:
            add_role_id_int = int(add_role_id)
            remove_role_id_int = int(remove_role_id)
            
            guild_id = ctx.guild.id
            if guild_id not in self.role_settings:
                self.role_settings[guild_id] = {}
            
            self.role_settings[guild_id]['add_role_id'] = add_role_id_int
            self.role_settings[guild_id]['remove_role_id'] = remove_role_id_int
            
            await ctx.reply(
                f"Настройки ролей для заявок обновлены!\n"
                f"Роль для выдачи: {add_role_id_int}\n"
                f"Роль для удаления: {remove_role_id_int}", 
                mention_author=False
            )
        except ValueError:
            await ctx.reply("Ошибка: ID ролей должны быть числовыми значениями", mention_author=False)

    @app_commands.command(name="setup_log_channels", description="Настроить каналы для логирования заявок")
    @app_commands.describe(approved_channel_id="ID канала для логирования одобренных заявок", 
                          rejected_channel_id="ID канала для логирования отклоненных заявок")
    @app_commands.default_permissions(administrator=True)
    async def setup_log_channels(self, interaction: discord.Interaction, approved_channel_id: str, rejected_channel_id: str):
        """Настроить ID каналов для логирования одобренных и отклоненных заявок"""
        try:
            approved_channel_id_int = int(approved_channel_id)
            rejected_channel_id_int = int(rejected_channel_id)
            
            guild_id = interaction.guild_id
            if guild_id not in self.log_channels:
                self.log_channels[guild_id] = {}
            
            self.log_channels[guild_id]['approved_channel_id'] = approved_channel_id_int
            self.log_channels[guild_id]['rejected_channel_id'] = rejected_channel_id_int
            
            # Сохраняем в базу данных
            await self.save_log_channel_to_db(guild_id, "approved", approved_channel_id_int)
            await self.save_log_channel_to_db(guild_id, "rejected", rejected_channel_id_int)
            
            await interaction.response.send_message(
                f"Настройки каналов для логирования обновлены!\n"
                f"Канал для одобренных заявок: {approved_channel_id_int}\n"
                f"Канал для отклоненных заявок: {rejected_channel_id_int}", 
                ephemeral=True
            )
        except ValueError:
            await interaction.response.send_message(
                "Ошибка: ID каналов должны быть числовыми значениями", 
                ephemeral=True
            )

    # Дублирующая текстовая команда на префиксе
    @commands.command(name="setup_log_channels")
    @commands.has_permissions(manage_guild=True)
    async def setup_log_channels_prefix(self, ctx: commands.Context, approved_channel_id: str, rejected_channel_id: str):
        """Текстовая команда !setup_log_channels с тем же поведением."""
        try:
            approved_channel_id_int = int(approved_channel_id)
            rejected_channel_id_int = int(rejected_channel_id)
            
            guild_id = ctx.guild.id
            if guild_id not in self.log_channels:
                self.log_channels[guild_id] = {}
            
            self.log_channels[guild_id]['approved_channel_id'] = approved_channel_id_int
            self.log_channels[guild_id]['rejected_channel_id'] = rejected_channel_id_int
            
            # Сохраняем в базу данных
            await self.save_log_channel_to_db(guild_id, "approved", approved_channel_id_int)
            await self.save_log_channel_to_db(guild_id, "rejected", rejected_channel_id_int)
            
            await ctx.reply(
                f"Настройки каналов для логирования обновлены!\n"
                f"Канал для одобренных заявок: {approved_channel_id_int}\n"
                f"Канал для отклоненных заявок: {rejected_channel_id_int}", 
                mention_author=False
            )
        except ValueError:
            await ctx.reply("Ошибка: ID каналов должны быть числовыми значениями", mention_author=False)

    async def load_log_channels_from_db(self):
        """Загрузить настройки каналов логирования из базы данных"""
        async with async_session() as db:
            from sqlalchemy import select
            from database.models import ChannelSettings
            stmt = select(ChannelSettings).where(ChannelSettings.setting_type.like("log_%_channel"))
            result = await db.execute(stmt)
            settings = result.scalars().all()
            
            for setting in settings:
                guild_id = setting.guild_id
                
                if guild_id not in self.log_channels:
                    self.log_channels[guild_id] = {}
                
                if setting.setting_type == "log_approved_channel":
                    self.log_channels[guild_id]['approved_channel_id'] = setting.channel_id
                elif setting.setting_type == "log_rejected_channel":
                    self.log_channels[guild_id]['rejected_channel_id'] = setting.channel_id

    async def save_log_channel_to_db(self, guild_id: int, channel_type: str, channel_id: int):
        """Сохранить канал логирования в базу данных"""
        async with async_session() as db:
            from sqlalchemy import select
            from database.models import ChannelSettings
            # Удаляем существующую запись, если она есть
            existing_stmt = select(ChannelSettings).where(
                ChannelSettings.guild_id == guild_id,
                ChannelSettings.setting_type == f"log_{channel_type}_channel"
            )
            result = await db.execute(existing_stmt)
            existing = result.scalars().first()
            
            if existing:
                db.delete(existing)
            
            # Создаем новую запись
            new_setting = ChannelSettings(
                guild_id=guild_id,
                setting_type=f"log_{channel_type}_channel",
                channel_id=channel_id
            )
            db.add(new_setting)
            await db.commit()

    async def send_application_log(self, guild: discord.Guild, application: FamilyApplication, status: str, reviewer: discord.User = None):
        """Отправить лог заявки в соответствующий канал и удалить заявку из базы данных"""
        guild_id = guild.id
        if guild_id not in self.log_channels:
            return  # Каналы логирования не настроены
        
        if status == "approved":
            channel_id = self.log_channels[guild_id].get('approved_channel_id')
        elif status == "rejected":
            channel_id = self.log_channels[guild_id].get('rejected_channel_id')
        else:
            return  # Неподдерживаемый статус
        
        if not channel_id:
            return  # Канал для этого статуса не настроен
        
        channel = guild.get_channel(channel_id)
        if not channel:
            try:
                channel = await guild.fetch_channel(channel_id)
            except discord.NotFound:
                print(f"Канал с ID {channel_id} не найден в гильдии {guild_id}")
                return
        
        if not channel:
            print(f"Канал с ID {channel_id} не найден в гильдии {guild_id}")
            return
        
        # Получаем пользователя, подавшего заявку
        applicant = guild.get_member(application.user_id)
        if not applicant:
            try:
                applicant = await guild.fetch_member(application.user_id)
            except discord.NotFound:
                applicant = None
        
        # Показываем пользователя в формате @username#discriminator
        applicant_display = f"<@{application.user_id}>" if applicant else f"ID: {application.user_id}"
        
        # Формируем Embed для сообщения
        if status == "approved":
            embed_color = discord.Color.green()
            embed_title = "✅ Заявка одобрена"
            action_text = "**Одобрено**"
        else:
            embed_color = discord.Color.red()
            embed_title = "❌ Заявка отклонена"
            action_text = "**Отклонено**"
        
        embed = discord.Embed(
            title=embed_title,
            color=embed_color,
            timestamp=application.created_at
        )
        embed.add_field(name="Пользователь", value=applicant_display, inline=False)
        embed.add_field(name="Статус", value=action_text, inline=False)
        
        # Добавляем информацию из заявки
        answers = json.loads(application.answers)
        for key, value in answers.items():
            embed.add_field(name=f"Вопрос {key[1:]}", value=value[:1024], inline=False)
        
        if reviewer:
            embed.set_footer(text=f"Решение принято: {reviewer.display_name}")
        
        try:
            await channel.send(embed=embed)
            
            # Удаляем заявку из базы данных после отправки лога
            # Объект application был получен из сессии, но для удаления нужно получить его заново в новой сессии
            async with async_session() as db:
                from sqlalchemy import select
                # Получаем заявку заново в текущей сессии
                stmt = select(FamilyApplication).where(FamilyApplication.id == application.id)
                result = await db.execute(stmt)
                application_to_delete = result.scalar_one_or_none()
                
                if application_to_delete:
                    db.delete(application_to_delete)
                    await db.commit()
                
        except discord.Forbidden:
            print(f"Нет прав для отправки сообщения в канал {channel_id}")
        except Exception as e:
            print(f"Ошибка при отправке лога в канал {channel_id}: {e}")

    async def update_all_review_panels(self, guild_id: int):
        """Вручную обновить все панели проверки для указанной гильдии"""
        for panel_info in self.review_panels[:]:  # используем срез для безопасного перебора
            try:
                if panel_info['guild_id'] != guild_id:
                    continue
                    
                channel_id = panel_info['channel_id']
                message_id = panel_info['message_id']
                
                channel = self.bot.get_channel(channel_id)
                if not channel:
                    channel = await self.bot.fetch_channel(channel_id)
                
                message = await channel.fetch_message(message_id)
                
                # Получаем новое количество заявок
                pending_count = await self._get_pending_applications_count(guild_id)
                
                # Создаем новое embed с обновленным количеством
                embed = discord.Embed(
                    title="Проверка заявок в семью",
                    description=(
                        f"Нажмите кнопку ниже, чтобы посмотреть следующую **ожидающую** заявку.\n"
                        f"Бот покажет её вам с кнопками **Одобрить / Отклонить**.\n\n"
                        f"**Всего ожидающих заявок:** {pending_count}"
                    ),
                    colour=discord.Colour.blue(),
                )
                
                # Обновляем сообщение
                await message.edit(embed=embed)
                
            except discord.NotFound:
                # Если сообщение или канал не найден, удаляем из списка
                if panel_info in self.review_panels:
                    self.review_panels.remove(panel_info)
            except Exception as e:
                print(f"Ошибка при обновлении панели: {e}")

    async def _get_next_pending_application(
        self, guild_id: Optional[int]
    ) -> Optional[FamilyApplication]:
        async with async_session() as db:
            stmt = select(FamilyApplication).where(FamilyApplication.status == "pending")
            if guild_id:
                stmt = stmt.where(FamilyApplication.guild_id == guild_id)
            stmt = stmt.order_by(FamilyApplication.created_at.asc())

            result = await db.execute(stmt)
            return result.scalars().first()

    @app_commands.command(name="setup_family_panel", description="Создать панель заявок в этом канале")
    async def setup_family_panel(self, interaction: discord.Interaction):
        embed = discord.Embed(
            title="Заявки в семью",
            description=(
                "Нажми на кнопку ниже, чтобы подать заявку в семью.\n\n"
                "Бот откроет с тобой личный диалог и задаст нужные вопросы."
            ),
            colour=discord.Colour.green(),
        )
        view = FamilyApplyView()
        await interaction.channel.send(embed=embed, view=view)
        await interaction.response.send_message(
            "Панель заявок создана в этом канале.", ephemeral=True
        )

    # Дублирующая текстовая команда на случай проблем со слэш-командами
    @commands.command(name="setup_family_panel")
    @commands.has_permissions(manage_guild=True)
    async def setup_family_panel_prefix(self, ctx: commands.Context):
        """Текстовая команда !setup_family_panel с тем же поведением."""
        embed = discord.Embed(
            title="Заявки в семью",
            description=(
                "Нажми на кнопку ниже, чтобы подать заявку в семью.\n\n"
                "Бот откроет с тобой личный диалог и задаст нужные вопросы."
            ),
            colour=discord.Colour.green(),
        )
        view = FamilyApplyView()
        await ctx.channel.send(embed=embed, view=view)
        await ctx.reply("Панель заявок создана в этом канале.", mention_author=False)

    async def _get_pending_applications_count(self, guild_id: Optional[int]) -> int:
        """Получить количество ожидающих заявок"""
        async with async_session() as db:
            stmt = select(FamilyApplication).where(FamilyApplication.status == "pending")
            if guild_id:
                stmt = stmt.where(FamilyApplication.guild_id == guild_id)
            result = await db.execute(stmt)
            applications = result.scalars().all()
            return len(applications)

    @app_commands.command(
        name="family_review_panel",
        description="Создать панель для проверки заявок (админ-канал)",
    )
    async def family_review_panel(self, interaction: discord.Interaction):
        """Создаёт сообщение-панель в текущем канале для админов."""
        pending_count = await self._get_pending_applications_count(interaction.guild_id)
        
        embed = discord.Embed(
            title="Проверка заявок в семью",
            description=(
                f"Нажмите кнопку ниже, чтобы посмотреть следующую **ожидающую** заявку.\n"
                f"Бот покажет её вам с кнопками **Одобрить / Отклонить**.\n\n"
                f"**Всего ожидающих заявок:** {pending_count}"
            ),
            colour=discord.Colour.blue(),
        )
        view = FamilyReviewPanelView()
        sent_message = await interaction.channel.send(embed=embed, view=view)
        
        # Добавляем информацию о панели для отслеживания
        panel_info = {
            'channel_id': interaction.channel_id,
            'message_id': sent_message.id,
            'guild_id': interaction.guild_id
        }
        self.review_panels.append(panel_info)
        
        await interaction.response.send_message(
            "Панель проверки заявок создана в этом канале.", ephemeral=True
        )

    # Дублирующая текстовая команда на префиксе
    @commands.command(name="family_review_panel")
    @commands.has_permissions(manage_guild=True)
    async def family_review_panel_prefix(self, ctx: commands.Context):
        """Текстовая команда !family_review_panel для создания панели проверки заявок."""
        pending_count = await self._get_pending_applications_count(ctx.guild.id)
        
        embed = discord.Embed(
            title="Проверка заявок в семью",
            description=(
                f"Нажмите кнопку ниже, чтобы посмотреть следующую **ожидающую** заявку.\n"
                f"Бот покажет её вам с кнопками **Одобрить / Отклонить**.\n\n"
                f"**Всего ожидающих заявок:** {pending_count}"
            ),
            colour=discord.Colour.blue(),
        )
        view = FamilyReviewPanelView()
        sent_message = await ctx.channel.send(embed=embed, view=view)
        
        # Добавляем информацию о панели для отслеживания
        panel_info = {
            'channel_id': ctx.channel.id,
            'message_id': sent_message.id,
            'guild_id': ctx.guild.id
        }
        self.review_panels.append(panel_info)
        
        await ctx.reply("Панель проверки заявок создана в этом канале.", mention_author=False)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        """Обрабатываем ответы в ЛС по шагам."""
        if message.author.bot:
            return

        # работаем только с ЛС
        if not isinstance(message.channel, discord.DMChannel):
            return

        session = self.sessions.get(message.author.id)
        if not session:
            return

        # сохраняем ответ на текущий вопрос
        question_key = f"q{session.step_index + 1}"
        # сохраняем текст как есть — ссылки, текст, всё, что отправит человек
        session.answers[question_key] = message.content.strip()
        session.step_index += 1

        # если ещё есть вопросы — задаём следующий
        if session.step_index < len(QUESTIONS):
            await message.channel.send(QUESTIONS[session.step_index])
            return

        # вопросы кончились — сохраняем заявку в БД
        async with async_session() as db:
            application = FamilyApplication(
                guild_id=session.guild_id,
                user_id=session.user_id,
                status="pending",
                answers=json.dumps(session.answers, ensure_ascii=False),
            )
            db.add(application)
            await db.commit()

        # убираем сессию
        self.sessions.pop(message.author.id, None)

        # финальное сообщение
        await message.channel.send(
            "✅ Спасибо! Твоя заявка отправлена на рассмотрение администрации.\n"
            "Ответ придёт сюда или на сервере, когда заявку проверят."
        )

    async def assign_roles_on_approval(self, guild: discord.Guild, user_id: int):
        """Выдать и забрать роли при одобрении заявки"""
        guild_id = guild.id
        if guild_id in self.role_settings:
            add_role_id = self.role_settings[guild_id].get('add_role_id')
            remove_role_id = self.role_settings[guild_id].get('remove_role_id')
            
            if add_role_id or remove_role_id:
                member = guild.get_member(user_id)
                if not member:
                    # Если участника нет в гильдии, пробуем получить его через API
                    try:
                        member = await guild.fetch_member(user_id)
                    except discord.NotFound:
                        print(f"Участник с ID {user_id} не найден в гильдии {guild_id}")
                        return
                
                if member:
                    try:
                        roles_to_add = []
                        roles_to_remove = []
                        
                        if add_role_id:
                            role_to_add = guild.get_role(add_role_id)
                            if role_to_add:
                                roles_to_add.append(role_to_add)
                        
                        if remove_role_id:
                            role_to_remove = guild.get_role(remove_role_id)
                            if role_to_remove:
                                roles_to_remove.append(role_to_remove)
                        
                        # Сначала удаляем роли, потом добавляем (чтобы избежать конфликта)
                        for role in roles_to_remove:
                            await member.remove_roles(role)
                        
                        for role in roles_to_add:
                            await member.add_roles(role)
                            
                        print(f"Роли успешно обновлены для пользователя {user_id}")
                        
                    except discord.Forbidden:
                        print(f"Нет прав для изменения ролей у пользователя {user_id}")
                    except Exception as e:
                        print(f"Ошибка при изменении ролей: {e}")


class FamilyReviewPanelView(discord.ui.View):
    """Панель в админ-канале: показать следующую заявку."""

    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="📋 Показать следующую заявку",
        style=discord.ButtonStyle.primary,
        custom_id="family_review_next",
    )
    async def show_next(self, interaction: discord.Interaction, button: discord.ui.Button):
        cog: "FamilyApplications" = interaction.client.get_cog("FamilyApplications")  # type: ignore
        if not cog:
            await interaction.response.send_message(
                "Сервис заявок временно недоступен. Попробуйте позже.", ephemeral=True
            )
            return

        app = await cog._get_next_pending_application(interaction.guild_id)
        pending_count = await cog._get_pending_applications_count(interaction.guild_id)
        
        if not app:
            await interaction.response.send_message(
                f"Сейчас нет заявок в статусе **pending**.\n\n**Всего ожидающих заявок:** {pending_count}", ephemeral=True
            )
            return

        answers = json.loads(app.answers)
        embed = discord.Embed(
            title=f"Заявка #{app.id}",
            description=f"Пользователь ID: `{app.user_id}`\nСтатус: `{app.status}`\n\n**Всего ожидающих заявок:** {pending_count}",
            colour=discord.Colour.gold(),
        )
        for key, value in answers.items():
            embed.add_field(name=key, value=value[:1024], inline=False)

        view = SingleApplicationReviewView(application_id=app.id, target_user_id=app.user_id)
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)


class SingleApplicationReviewView(discord.ui.View):
    """Кнопки для одобрения / отклонения конкретной заявки."""

    def __init__(self, application_id: int, target_user_id: int):
        super().__init__(timeout=300)
        self.application_id = application_id
        self.target_user_id = target_user_id

    async def _update_status(self, new_status: str):
        async with async_session() as db:
            stmt = select(FamilyApplication).where(FamilyApplication.id == self.application_id)
            result = await db.execute(stmt)
            app_obj = result.scalars().first()
            if not app_obj:
                return False
            app_obj.status = new_status
            db.add(app_obj)
            await db.commit()
        return True

    @discord.ui.button(label="✅ Одобрить", style=discord.ButtonStyle.success)
    async def approve(self, interaction: discord.Interaction, button: discord.ui.Button):
        ok = await self._update_status("approved")
        if not ok:
            await interaction.response.send_message(
                "Не удалось обновить заявку (возможно, она уже изменена).", ephemeral=True
            )
            return

        # Получаем cog для доступа к функции изменения ролей
        cog: "FamilyApplications" = interaction.client.get_cog("FamilyApplications")
        if not cog:
            await interaction.response.send_message("Сервис заявок временно недоступен.", ephemeral=True)
            return

        # Получаем объект заявки для логирования
        async with async_session() as db:
            stmt = select(FamilyApplication).where(FamilyApplication.id == self.application_id)
            result = await db.execute(stmt)
            application = result.scalars().first()

        # Выполняем действия с ролями ТОЛЬКО при одобрении
        await cog.assign_roles_on_approval(interaction.guild, self.target_user_id)

        # Отправляем лог в канал
        if application:
            await cog.send_application_log(interaction.guild, application, "approved", interaction.user)

        # пробуем отправить уведомление пользователю
        user = interaction.client.get_user(self.target_user_id)
        if user:
            try:
                await user.send(
                    "✅ Ваша заявка в семью **одобрена**! Роли обновлены."
                )
            except discord.Forbidden:
                pass

        await interaction.response.edit_message(
            content="Заявка одобрена ✅", view=None
        )
        
        # Обновляем панели вручную, чтобы сразу отразить изменения
        await cog.update_all_review_panels(interaction.guild.id)

    @discord.ui.button(label="❌ Отклонить", style=discord.ButtonStyle.danger)
    async def reject(self, interaction: discord.Interaction, button: discord.ui.Button):
        ok = await self._update_status("rejected")
        if not ok:
            await interaction.response.send_message(
                "Не удалось обновить заявку (возможно, она уже изменена).", ephemeral=True
            )
            return

        # При отклонении НЕ изменяем роли

        # Получаем cog для отправки лога
        cog: "FamilyApplications" = interaction.client.get_cog("FamilyApplications")
        if not cog:
            await interaction.response.send_message("Сервис заявок временно недоступен.", ephemeral=True)
            return

        # Получаем объект заявки для логирования
        async with async_session() as db:
            stmt = select(FamilyApplication).where(FamilyApplication.id == self.application_id)
            result = await db.execute(stmt)
            application = result.scalars().first()

        # Отправляем лог в канал
        if application:
            await cog.send_application_log(interaction.guild, application, "rejected", interaction.user)

        user = interaction.client.get_user(self.target_user_id)
        if user:
            try:
                await user.send(
                    "❌ Ваша заявка в семью **отклонена**. Вы можете попробовать позже ещё раз или уточнить причины у администрации."
                )
            except discord.Forbidden:
                pass

        await interaction.response.edit_message(
            content="Заявка отклонена ❌", view=None
        )
        
        # Обновляем панели вручную, чтобы сразу отразить изменения
        await cog.update_all_review_panels(interaction.guild.id)


async def setup(bot: commands.Bot):
    await bot.add_cog(FamilyApplications(bot))

