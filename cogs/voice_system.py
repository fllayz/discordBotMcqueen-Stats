import asyncio
from datetime import datetime
from typing import Dict, Optional

import discord
from discord.ext import commands, tasks

from database.session import async_session
from database.models import VoiceSession, VoiceStats


class VoiceSystem(commands.Cog):
    """Трекинг активности в войсах и начисление очков."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        # user_id -> joined_at
        self._active_sessions: Dict[int, datetime] = {}
        # Хранение информации о временных каналах
        # channel_id -> owner_id
        self.temporary_channels: Dict[int, int] = {}
        # ID стартовых каналов, в которых будет происходить создание новых каналов
        # guild_id -> [channel_ids]
        self.creation_channel_ids: Dict[int, list] = {}
        self.update_stats_loop.start()
        # Загружаем настройки каналов из базы данных позже, когда бот будет готов
        self._initial_data_loaded = False

    async def cog_load(self) -> None:
        # Загружаем настройки каналов из базы данных при загрузке cog
        await self.load_creation_channels_from_db()
        self._initial_data_loaded = True

    async def load_creation_channels_from_db(self):
        """Загрузить стартовые каналы из базы данных"""
        async with async_session() as db:
            from sqlalchemy import select
            from database.models import ChannelSettings
            stmt = select(ChannelSettings).where(ChannelSettings.setting_type == "creation_channel")
            result = await db.execute(stmt)
            settings = result.scalars().all()
            
            for setting in settings:
                guild_id = setting.guild_id
                channel_id = setting.channel_id
                
                if guild_id not in self.creation_channel_ids:
                    self.creation_channel_ids[guild_id] = []
                
                self.creation_channel_ids[guild_id].append(channel_id)

    async def save_creation_channel_to_db(self, guild_id: int, channel_id: int):
        """Сохранить стартовый канал в базу данных"""
        async with async_session() as db:
            from sqlalchemy import select
            from database.models import ChannelSettings
            # Проверяем, не существует ли уже такой записи
            existing_stmt = select(ChannelSettings).where(
                ChannelSettings.guild_id == guild_id,
                ChannelSettings.channel_id == channel_id,
                ChannelSettings.setting_type == "creation_channel"
            )
            result = await db.execute(existing_stmt)
            existing = result.scalars().first()
            
            if not existing:
                new_setting = ChannelSettings(
                    guild_id=guild_id,
                    setting_type="creation_channel",
                    channel_id=channel_id
                )
                db.add(new_setting)
                await db.commit()

    async def remove_creation_channel_from_db(self, guild_id: int, channel_id: int):
        """Удалить стартовый канал из базы данных"""
        async with async_session() as db:
            from sqlalchemy import select
            from database.models import ChannelSettings
            stmt = select(ChannelSettings).where(
                ChannelSettings.guild_id == guild_id,
                ChannelSettings.channel_id == channel_id,
                ChannelSettings.setting_type == "creation_channel"
            )
            result = await db.execute(stmt)
            setting = result.scalars().first()
            
            if setting:
                db.delete(setting)
                await db.commit()

    def cog_unload(self) -> None:
        self.update_stats_loop.cancel()

    @commands.command(name="create_temp_channel")
    @commands.has_permissions(manage_channels=True)
    async def create_temp_channel_command(self, ctx: commands.Context, *, channel_name: str = "Временный канал"):
        """Создать временный голосовой канал (для администраторов)"""
        category = None
        # Попробуем найти категорию "Временные каналы" для организации
        for cat in ctx.guild.categories:
            if cat.name.lower() in ["временные каналы", "temp channels", "temporary channels"]:
                category = cat
                break
        
        # Если категории нет, создадим её
        if not category:
            category = await ctx.guild.create_category("Временные каналы")
        
        # Создаем временный голосовой канал
        overwrites = {
            ctx.guild.default_role: discord.PermissionOverwrite(connect=True)
        }
        
        channel = await ctx.guild.create_voice_channel(
            name=channel_name,
            category=category,
            user_limit=2,  # Устанавливаем лимит в 2 человека по умолчанию
            overwrites=overwrites
        )
        
        # Добавляем канал в список временных
        self.temporary_channels[channel.id] = ctx.author.id
        
        await ctx.send(f"Создан временный канал: {channel.mention}")
        
    @commands.command(name="my_temp_channel")
    async def create_personal_temp_channel(self, ctx: commands.Context, *, channel_name: str = "Мой канал"):
        """Создать личный временный голосовой канал"""
        # Проверяем, не находится ли пользователь уже в голосовом канале
        if ctx.author.voice:
            await ctx.send("Вы уже находитесь в голосовом канале!")
            return
        
        category = None
        # Попробуем найти категорию "Временные каналы" для организации
        for cat in ctx.guild.categories:
            if cat.name.lower() in ["временные каналы", "temp channels", "temporary channels"]:
                category = cat
                break
        
        # Если категории нет, создадим её
        if not category:
            category = await ctx.guild.create_category("Временные каналы")
        
        # Создаем личный временный голосовой канал
        overwrites = {
            ctx.guild.default_role: discord.PermissionOverwrite(connect=True),
            ctx.author: discord.PermissionOverwrite(manage_channels=True)  # Владелец канала получает права управления
        }
        
        channel = await ctx.guild.create_voice_channel(
            name=channel_name,
            category=category,
            user_limit=2,  # Устанавливаем лимит в 2 человека по умолчанию
            overwrites=overwrites
        )
        
        # Добавляем канал в список временных
        self.temporary_channels[channel.id] = ctx.author.id
        
        await ctx.send(f"Создан ваш личный временный канал: {channel.mention}. Вы являетесь владельцем этого канала.")
        
        # Перемещаем пользователя в созданный канал
        await ctx.author.move_to(channel)
        
    @commands.command(name="set_my_channel_settings")
    async def set_my_channel_settings(self, ctx: commands.Context, user_limit: int = 0, bitrate_kbps: int = 64):
        """Настроить параметры своего временного голосового канала"""
        # Проверяем, находится ли пользователь в голосовом канале
        if not ctx.author.voice or not ctx.author.voice.channel:
            await ctx.send("Вы должны находиться во временном голосовом канале, чтобы изменить его параметры.")
            return
            
        channel = ctx.author.voice.channel
        
        # Проверяем, является ли канал временным и принадлежит ли он пользователю
        if channel.id not in self.temporary_channels or self.temporary_channels[channel.id] != ctx.author.id:
            await ctx.send("Этот канал не является вашим временным каналом.")
            return
        
        # Обновляем параметры канала
        try:
            await channel.edit(
                user_limit=user_limit if user_limit > 0 else 0,  # 0 означает без ограничений
                bitrate=min(max(bitrate_kbps * 1000, 8000), ctx.guild.bitrate_limit)  # Конвертируем кбит/с в бит/с
            )
            
            await ctx.send(f"Параметры вашего канала {channel.mention} обновлены: лимит пользователей - {user_limit if user_limit > 0 else 'без ограничений'}, битрейт - {bitrate_kbps}kbps")
        except discord.Forbidden:
            await ctx.send("У бота недостаточно прав для изменения параметров канала.")
        except Exception as e:
            await ctx.send(f"Ошибка при изменении параметров канала: {e}")

    @commands.Cog.listener()
    async def on_voice_state_update(
        self,
        member: discord.Member,
        before: discord.VoiceState,
        after: discord.VoiceState,
    ):
        # Простая заглушка: фиксуем вход/выход из канала
        now = datetime.utcnow()

        # Вышел из канала (покинул сервер или отключился от канала)
        if before.channel and not after.channel:
            joined_at: Optional[datetime] = self._active_sessions.pop(member.id, None)
            if joined_at:
                duration = int((now - joined_at).total_seconds())
                async with async_session() as session:
                    db_session = VoiceSession(
                        guild_id=member.guild.id,
                        user_id=member.id,
                        channel_id=before.channel.id,
                        started_at=joined_at,
                        ended_at=now,
                        duration_seconds=duration,
                    )
                    session.add(db_session)
                    await session.commit()
            
            # Проверяем, нужно ли удалить временный канал
            await self.check_and_delete_temp_channel(before.channel, member.guild)

        # Зашёл в канал (подключился к серверу)
        if after.channel and not before.channel:
            self._active_sessions[member.id] = now
            
            # Проверяем, не является ли канал стартовым для создания новых
            guild_id = member.guild.id
            if guild_id in self.creation_channel_ids:
                if after.channel.id in self.creation_channel_ids[guild_id]:
                    # Создаем новый временный канал для пользователя
                    await self.create_temp_channel_for_user(member, after.channel.category)

        # Перемещение между каналами на одном сервере
        elif after.channel and before.channel and after.channel.id != before.channel.id:
            # Проверяем, перешел ли пользователь в стартовый канал
            guild_id = member.guild.id
            if guild_id in self.creation_channel_ids:
                if after.channel.id in self.creation_channel_ids[guild_id]:
                    # Создаем новый временный канал для пользователя
                    await self.create_temp_channel_for_user(member, after.channel.category)
            
            # Проверяем, покинул ли пользователь свой временный канал
            if before.channel.id in self.temporary_channels and self.temporary_channels[before.channel.id] == member.id:
                # Пользователь покинул свой временный канал, но переместился в другой
                # Не удаляем канал, т.к. пользователь просто переместился
                pass  # Не удаляем канал, если пользователь просто перешел в другой канал
                    
    async def create_temp_channel_for_user(self, member: discord.Member, category):
        """Создать временный канал для пользователя и переместить его туда"""
        try:
            # Создаем новый временный канал
            overwrites = {
                member.guild.default_role: discord.PermissionOverwrite(connect=True),
                member: discord.PermissionOverwrite(manage_channels=True)  # Владелец канала получает права управления
            }
            
            channel_name = f"Канал {member.display_name}"
            new_channel = await member.guild.create_voice_channel(
                name=channel_name,
                category=category,
                user_limit=2,  # Устанавливаем лимит в 2 человека по умолчанию
                overwrites=overwrites
            )
            
            # Добавляем канал в список временных
            self.temporary_channels[new_channel.id] = member.id
            
            # Перемещаем пользователя в новый канал
            await member.move_to(new_channel)
            
            # Добавляем пользователя в сессию для отслеживания времени
            now = datetime.utcnow()
            self._active_sessions[member.id] = now
            
            print(f"Создан временный канал {new_channel.name} для пользователя {member.display_name}")
        except Exception as e:
            print(f"Ошибка при создании временного канала для {member.display_name}: {e}")

    async def check_and_delete_temp_channel(self, channel, guild):
        """Проверить и удалить временный канал, если в нем больше нет пользователей"""
        if channel.id in self.temporary_channels:
            # Дополнительная проверка на наличие людей в голосовом канале
            try:
                # Обновляем информацию о канале, чтобы быть уверенным в актуальности данных
                fresh_channel = guild.get_channel(channel.id)
                if not fresh_channel:
                    # Канал уже удален
                    if channel.id in self.temporary_channels:
                        del self.temporary_channels[channel.id]
                    return
                
                # Получаем актуальный список участников
                members_in_channel = fresh_channel.members
                
                # Проверяем, есть ли еще участники в канале
                if len(members_in_channel) == 0:
                    # Удаляем запись о временном канале
                    del self.temporary_channels[fresh_channel.id]
                    # Удаляем сам канал
                    await fresh_channel.delete(reason="Временный канал: пустой")
                    print(f"Канал '{fresh_channel.name}' удален: стал пустым")
                else:
                    # В канале есть пользователи, не удаляем
                    print(f"Канал '{fresh_channel.name}' не удален: в нем {len(members_in_channel)} пользователей")
            except discord.NotFound:
                # Канал уже удален где-то в другом месте
                if channel.id in self.temporary_channels:
                    del self.temporary_channels[channel.id]
            except Exception as e:
                print(f"Ошибка при проверке и удалении временного канала: {e}")

    @commands.command(name="set_creation_channel")
    @commands.has_permissions(manage_channels=True)
    async def set_creation_channel(self, ctx: commands.Context, channel: discord.VoiceChannel):
        """Установить голосовой канал как стартовый для создания временных каналов"""
        guild_id = ctx.guild.id
        
        if guild_id not in self.creation_channel_ids:
            self.creation_channel_ids[guild_id] = []
        
        if channel.id in self.creation_channel_ids[guild_id]:
            await ctx.send(f"Канал {channel.mention} уже является стартовым каналом для создания временных каналов.")
            return
        
        self.creation_channel_ids[guild_id].append(channel.id)
        
        # Сохраняем в базу данных
        await self.save_creation_channel_to_db(guild_id, channel.id)
        
        await ctx.send(f"Канал {channel.mention} установлен как стартовый канал для создания временных каналов. Пользователи, заходящие в него, будут автоматически перемещены в новые каналы.")
        
    @commands.command(name="remove_creation_channel")
    @commands.has_permissions(manage_channels=True)
    async def remove_creation_channel(self, ctx: commands.Context, channel: discord.VoiceChannel):
        """Убрать голосовой канал из стартовых для создания временных каналов"""
        guild_id = ctx.guild.id
        
        if guild_id not in self.creation_channel_ids or channel.id not in self.creation_channel_ids[guild_id]:
            await ctx.send(f"Канал {channel.mention} не является стартовым каналом для создания временных каналов.")
            return
        
        self.creation_channel_ids[guild_id].remove(channel.id)
        
        # Удаляем из базы данных
        await self.remove_creation_channel_from_db(guild_id, channel.id)
        
        await ctx.send(f"Канал {channel.mention} больше не является стартовым каналом для создания временных каналов.")
        
    @commands.command(name="select_my_channel")
    async def select_my_channel_command(self, ctx: commands.Context):
        """Отправить меню для выбора и настройки своего временного канала"""
        # Находим все каналы, которыми владеет пользователь
        user_channels = []
        for channel_id, owner_id in self.temporary_channels.items():
            if owner_id == ctx.author.id:
                channel = ctx.guild.get_channel(channel_id)
                if channel:
                    user_channels.append(channel)
        
        if not user_channels:
            await ctx.send("У вас нет временных каналов, которыми вы владеете.")
            return
        
        # Создаем View с кнопками для каждого канала
        view = SelectChannelView(user_channels)
        embed = discord.Embed(
            title="Выберите канал для настройки",
            description="Нажмите на кнопку с названием канала, который вы хотите настроить",
            colour=discord.Colour.blurple(),
        )
        await ctx.send(embed=embed, view=view)

    @commands.command(name="setup_temp_channel_here")
    async def setup_temp_channel_here_command(self, ctx: commands.Context):
        """Отправить панель настройки для канала, в котором вы находитесь"""
        # Проверяем, находится ли пользователь в голосовом канале
        if not ctx.author.voice or not ctx.author.voice.channel:
            await ctx.send("Вы должны находиться в голосовом канале, чтобы использовать эту команду.")
            return
            
        channel = ctx.author.voice.channel
        
        # Проверяем, является ли канал временным и принадлежит ли он пользователю
        if channel.id not in self.temporary_channels or self.temporary_channels[channel.id] != ctx.author.id:
            await ctx.send("Этот канал не является вашим временным каналом.")
            return
        
        # Отправляем панель управления каналом
        view = TempChannelSettingsView()
        embed = discord.Embed(
            title=f"🔧 Настройка канала {channel.name}",
            description=(
                "**ВНИМАНИЕ:** Вы должны находиться в вашем временном канале для использования этой панели.\n\n"
                "**🔒 Закрыть канал** – Запретить доступ посторонним, только приглашённые пользователи смогут присоединиться\n"
                "**🔓 Открыть канал** – Разрешить доступ любому пользователю сервера\n"
                "**➕ Увеличить лимит** – Увеличить максимальное количество пользователей в канале\n"
                "**➖ Уменьшить лимит** – Уменьшить максимальное количество пользователей в канале\n"
                "**🔊 Увеличить битрейт** – Повысить качество звука в канале\n"
                "**🔉 Уменьшить битрейт** – Понизить качество звука в канале\n"
                "**🗑️ Удалить канал** – Удалить канал навсегда"
            ),
            colour=discord.Colour.blurple(),
        )
        await ctx.send(embed=embed, view=view)

    @commands.command(name="temp_channel_menu")
    async def temp_channel_menu_command(self, ctx: commands.Context):
        """Отправить меню управления временным каналом"""
        view = TempChannelSettingsView()
        embed = discord.Embed(
            title="🔧 Настройка временного канала",
            description=(
                "**ВНИМАНИЕ:** Вы должны находиться в вашем временном канале для использования этой панели.\n\n"
                "**🔒 Закрыть канал** – Запретить доступ посторонним, только приглашённые пользователи смогут присоединиться\n"
                "**🔓 Открыть канал** – Разрешить доступ любому пользователю сервера\n"
                "**➕ Увеличить лимит** – Увеличить максимальное количество пользователей в канале\n"
                "**➖ Уменьшить лимит** – Уменьшить максимальное количество пользователей в канале\n"
                "**🔊 Увеличить битрейт** – Повысить качество звука в канале\n"
                "**🔉 Уменьшить битрейт** – Понизить качество звука в канале\n"
                "**🗑️ Удалить канал** – Удалить канал навсегда"
            ),
            colour=discord.Colour.blurple(),
        )
        await ctx.send(embed=embed, view=view)

    @tasks.loop(minutes=1)
    async def update_stats_loop(self):
        # В будущем сюда можно вынести начисление очков и выдачу ролей
        await asyncio.sleep(0)

    @update_stats_loop.before_loop
    async def before_update_stats_loop(self):
        await self.bot.wait_until_ready()


class SelectChannelView(discord.ui.View):
    def __init__(self, user_channels):
        super().__init__(timeout=300)
        self.user_channels = user_channels
        
        # Создаем кнопки для каждого канала пользователя
        for i, channel in enumerate(user_channels):
            # Ограничиваем длину названия канала для кнопки
            button_label = channel.name[:50] + "..." if len(channel.name) > 50 else channel.name
            self.add_item(ChannelSelectButton(label=button_label, channel_id=channel.id))


class ChannelSelectButton(discord.ui.Button):
    def __init__(self, label: str, channel_id: int):
        super().__init__(label=label, style=discord.ButtonStyle.primary)
        self.channel_id = channel_id

    async def callback(self, interaction: discord.Interaction):
        # Находим канал по ID
        channel = interaction.guild.get_channel(self.channel_id)
        
        if not channel:
            await interaction.response.send_message("Канал не найден.", ephemeral=True)
            return
        
        # Проверяем, является ли канал временным и принадлежит ли он пользователю
        cog: VoiceSystem = interaction.client.get_cog("VoiceSystem")
        if self.channel_id not in cog.temporary_channels or cog.temporary_channels[self.channel_id] != interaction.user.id:
            await interaction.response.send_message("Этот канал не является вашим временным каналом.", ephemeral=True)
            return
        
        # Перемещаем пользователя в канал, если он не там
        if not interaction.user.voice or interaction.user.voice.channel.id != self.channel_id:
            try:
                if interaction.user.voice and interaction.user.voice.channel:
                    # Пользователь в другом канале, перемещаем
                    await interaction.user.move_to(channel)
                else:
                    # Пользователь не в голосовом канале, присоединяем
                    pass  # Ничего не делаем, так как пользователь не может быть "присоединен" ботом без приглашения
            except discord.Forbidden:
                await interaction.response.send_message(f"Бот не имеет прав для перемещения вас в канал {channel.name}.", ephemeral=True)
                return
        
        # Отправляем меню настроек канала
        view = TempChannelSettingsView()
        embed = discord.Embed(
            title=f"Настройка канала {channel.name}",
            description="Используйте кнопки ниже для настройки вашего временного голосового канала",
            colour=discord.Colour.blurple(),
        )
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)


class TempChannelSettingsView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=300)

    @discord.ui.button(emoji="🔒", style=discord.ButtonStyle.secondary)
    async def lock_channel(self, interaction: discord.Interaction, button: discord.ui.Button):
        """Заблокировать канал - только приглашенные пользователи могут присоединиться"""
        member = interaction.user
        if not member.voice or not member.voice.channel:
            await interaction.response.send_message("Вы должны находиться во временном голосовом канале, чтобы изменить его параметры.", ephemeral=True)
            return
            
        channel = member.voice.channel
        
        # Проверяем, является ли канал временным и принадлежит ли он пользователю
        cog: VoiceSystem = interaction.client.get_cog("VoiceSystem")
        if channel.id not in cog.temporary_channels or cog.temporary_channels[channel.id] != member.id:
            await interaction.response.send_message("Этот канал не является вашим временным каналом.", ephemeral=True)
            return
        
        try:
            # Закрываем канал для других пользователей
            await channel.set_permissions(interaction.guild.default_role, connect=False)
            await interaction.response.send_message(f"🔒 Канал {channel.name} закрыт. Только приглашенные пользователи могут присоединиться.", ephemeral=True)
        except discord.Forbidden:
            await interaction.response.send_message("У бота недостаточно прав для изменения настроек канала.", ephemeral=True)

    @discord.ui.button(emoji="🔓", style=discord.ButtonStyle.secondary)
    async def unlock_channel(self, interaction: discord.Interaction, button: discord.ui.Button):
        """Разблокировать канал - любой пользователь может присоединиться"""
        member = interaction.user
        if not member.voice or not member.voice.channel:
            await interaction.response.send_message("Вы должны находиться во временном голосовом канале, чтобы изменить его параметры.", ephemeral=True)
            return
            
        channel = member.voice.channel
        
        # Проверяем, является ли канал временным и принадлежит ли он пользователю
        cog: VoiceSystem = interaction.client.get_cog("VoiceSystem")
        if channel.id not in cog.temporary_channels or cog.temporary_channels[channel.id] != member.id:
            await interaction.response.send_message("Этот канал не является вашим временным каналом.", ephemeral=True)
            return
        
        try:
            # Открываем канал для других пользователей
            await channel.set_permissions(interaction.guild.default_role, connect=True)
            await interaction.response.send_message(f"🔓 Канал {channel.name} открыт. Любой пользователь может присоединиться.", ephemeral=True)
        except discord.Forbidden:
            await interaction.response.send_message("У бота недостаточно прав для изменения настроек канала.", ephemeral=True)

    @discord.ui.button(emoji="➕", style=discord.ButtonStyle.secondary)
    async def increase_user_limit(self, interaction: discord.Interaction, button: discord.ui.Button):
        """Увеличить лимит пользователей в канале"""
        member = interaction.user
        if not member.voice or not member.voice.channel:
            await interaction.response.send_message("Вы должны находиться во временном голосовом канале, чтобы изменить его параметры.", ephemeral=True)
            return
            
        channel = member.voice.channel
        
        # Проверяем, является ли канал временным и принадлежит ли он пользователю
        cog: VoiceSystem = interaction.client.get_cog("VoiceSystem")
        if channel.id not in cog.temporary_channels or cog.temporary_channels[channel.id] != member.id:
            await interaction.response.send_message("Этот канал не является вашим временным каналом.", ephemeral=True)
            return
        
        try:
            new_limit = min(channel.user_limit + 1, 99)  # Максимум 99 пользователей
            await channel.edit(user_limit=new_limit)
            await interaction.response.send_message(f"👥 Лимит пользователей в канале {channel.name} увеличен до {new_limit}.", ephemeral=True)
        except discord.Forbidden:
            await interaction.response.send_message("У бота недостаточно прав для изменения настроек канала.", ephemeral=True)

    @discord.ui.button(emoji="➖", style=discord.ButtonStyle.secondary)
    async def decrease_user_limit(self, interaction: discord.Interaction, button: discord.ui.Button):
        """Уменьшить лимит пользователей в канале"""
        member = interaction.user
        if not member.voice or not member.voice.channel:
            await interaction.response.send_message("Вы должны находиться во временном голосовом канале, чтобы изменить его параметры.", ephemeral=True)
            return
            
        channel = member.voice.channel
        
        # Проверяем, является ли канал временным и принадлежит ли он пользователю
        cog: VoiceSystem = interaction.client.get_cog("VoiceSystem")
        if channel.id not in cog.temporary_channels or cog.temporary_channels[channel.id] != member.id:
            await interaction.response.send_message("Этот канал не является вашим временным каналом.", ephemeral=True)
            return
        
        try:
            new_limit = max(channel.user_limit - 1, 0)  # Минимум 0 пользователей
            await channel.edit(user_limit=new_limit)
            await interaction.response.send_message(f"👥 Лимит пользователей в канале {channel.name} уменьшен до {new_limit}.", ephemeral=True)
        except discord.Forbidden:
            await interaction.response.send_message("У бота недостаточно прав для изменения настроек канала.", ephemeral=True)

    @discord.ui.button(emoji="🔊", style=discord.ButtonStyle.secondary)
    async def increase_bitrate(self, interaction: discord.Interaction, button: discord.ui.Button):
        """Увеличить битрейт канала (качество звука)"""
        member = interaction.user
        if not member.voice or not member.voice.channel:
            await interaction.response.send_message("Вы должны находиться во временном голосовом канале, чтобы изменить его параметры.", ephemeral=True)
            return
            
        channel = member.voice.channel
        
        # Проверяем, является ли канал временным и принадлежит ли он пользователю
        cog: VoiceSystem = interaction.client.get_cog("VoiceSystem")
        if channel.id not in cog.temporary_channels or cog.temporary_channels[channel.id] != member.id:
            await interaction.response.send_message("Этот канал не является вашим временным каналом.", ephemeral=True)
            return
        
        try:
            max_bitrate = member.guild.bitrate_limit
            new_bitrate = min(channel.bitrate + 8000, max_bitrate)  # Увеличиваем на 8 кбит/с
            await channel.edit(bitrate=new_bitrate)
            await interaction.response.send_message(f"🔊 Битрейт канала {channel.name} увеличен до {new_bitrate//1000} кбит/с.", ephemeral=True)
        except discord.Forbidden:
            await interaction.response.send_message("У бота недостаточно прав для изменения настроек канала.", ephemeral=True)

    @discord.ui.button(emoji="🔉", style=discord.ButtonStyle.secondary)
    async def decrease_bitrate(self, interaction: discord.Interaction, button: discord.ui.Button):
        """Уменьшить битрейт канала (качество звука)"""
        member = interaction.user
        if not member.voice or not member.voice.channel:
            await interaction.response.send_message("Вы должны находиться во временном голосовом канале, чтобы изменить его параметры.", ephemeral=True)
            return
            
        channel = member.voice.channel
        
        # Проверяем, является ли канал временным и принадлежит ли он пользователю
        cog: VoiceSystem = interaction.client.get_cog("VoiceSystem")
        if channel.id not in cog.temporary_channels or cog.temporary_channels[channel.id] != member.id:
            await interaction.response.send_message("Этот канал не является вашим временным каналом.", ephemeral=True)
            return
        
        try:
            min_bitrate = 8000  # Минимальный битрейт 8 кбит/с
            new_bitrate = max(channel.bitrate - 8000, min_bitrate)  # Уменьшаем на 8 кбит/с
            await channel.edit(bitrate=new_bitrate)
            await interaction.response.send_message(f"🔉 Битрейт канала {channel.name} уменьшен до {new_bitrate//1000} кбит/с.", ephemeral=True)
        except discord.Forbidden:
            await interaction.response.send_message("У бота недостаточно прав для изменения настроек канала.", ephemeral=True)

    @discord.ui.button(emoji="🗑️", style=discord.ButtonStyle.danger)
    async def delete_channel(self, interaction: discord.Interaction, button: discord.ui.Button):
        """Удалить канал навсегда"""
        member = interaction.user
        if not member.voice or not member.voice.channel:
            await interaction.response.send_message("Вы должны находиться во временном голосовом канале, чтобы удалить его.", ephemeral=True)
            return
            
        channel = member.voice.channel
        
        # Проверяем, является ли канал временным и принадлежит ли он пользователю
        cog: VoiceSystem = interaction.client.get_cog("VoiceSystem")
        if channel.id not in cog.temporary_channels or cog.temporary_channels[channel.id] != member.id:
            await interaction.response.send_message("Этот канал не является вашим временным каналом.", ephemeral=True)
            return
        
        try:
            # Удаляем запись о временном канале
            del cog.temporary_channels[channel.id]
            # Удаляем сам канал
            await channel.delete(reason="Удалено владельцем")
            await interaction.response.send_message(f"🗑️ Канал {channel.name} удален навсегда.", ephemeral=True)
        except discord.Forbidden:
            await interaction.response.send_message("У бота недостаточно прав для удаления канала.", ephemeral=True)

    # Метод для обновления кнопок в зависимости от текущего канала пользователя
    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        member = interaction.user
        if member.voice and member.voice.channel:
            channel = member.voice.channel
            cog: VoiceSystem = interaction.client.get_cog("VoiceSystem")
            if channel.id in cog.temporary_channels and cog.temporary_channels[channel.id] == member.id:
                # Пользователь находится в своем канале, разрешаем использование
                return True
            else:
                # Пользователь не в своем канале
                await interaction.response.send_message("Вы должны находиться в одном из ваших временных каналов для использования этой панели.", ephemeral=True)
                return False
        else:
            # Пользователь не в голосовом канале
            await interaction.response.send_message("Вы должны находиться в голосовом канале для использования этой панели.", ephemeral=True)
            return False


async def setup(bot: commands.Bot):
    await bot.add_cog(VoiceSystem(bot))

