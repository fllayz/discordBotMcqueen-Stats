"""Улучшенное главное меню бота с настройками всех систем"""
import discord
from discord import app_commands
from discord.ext import commands
from database.session import async_session
from database.models import ChannelSettings


class MainMenuView(discord.ui.View):
    """Главное меню с выбором раздела"""
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="⚙️ Настройки каналов", style=discord.ButtonStyle.primary, custom_id="main_settings", row=0)
    async def settings(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message(
                "❌ Только администраторы могут изменять настройки!",
                ephemeral=True
            )
            return
        
        embed = discord.Embed(
            title="⚙️ Настройки каналов сервера",
            description=(
                "Выберите систему для настройки:\n\n"
                "🎤 **Временные голосовые каналы**\n"
                "📮 **Система заявок в семью**\n"
                "🏰 **Система сборов (События)**\n"
                "🔄 **Система откатов МП**\n\n"
                "_Настройте каналы для корректной работы всех функций_"
            ),
            colour=discord.Colour.blue(),
        )
        await interaction.response.send_message(embed=embed, view=SettingsMenuView(), ephemeral=True)

    @discord.ui.button(label="🏰 Создать сбор", style=discord.ButtonStyle.green, custom_id="main_create_gather", row=0)
    async def create_gather(self, interaction: discord.Interaction, button: discord.ui.Button):
        # Импортируем тут чтобы избежать циклических импортов
        cog = interaction.client.get_cog("CollectSystem")
        if cog:
            from cogs.collect_system import GatheringCreateModal
            modal = GatheringCreateModal(cog)
            await interaction.response.send_modal(modal)
        else:
            await interaction.response.send_message(
                "❌ Система сборов временно недоступна.",
                ephemeral=True
            )

    @discord.ui.button(label="📋 Мои сборы", style=discord.ButtonStyle.secondary, custom_id="main_my_gathers", row=0)
    async def my_gathers(self, interaction: discord.Interaction, button: discord.ui.Button):
        cog = interaction.client.get_cog("CollectSystem")
        if cog:
            await cog.my_gatherings(interaction)
        else:
            await interaction.response.send_message(
                "❌ Система сборов временно недоступна.",
                ephemeral=True
            )

    @discord.ui.button(label="🔄 Откат от МП", style=discord.ButtonStyle.danger, custom_id="main_rollback", row=1)
    async def rollback(self, interaction: discord.Interaction, button: discord.ui.Button):
        cog = interaction.client.get_cog("RollbackSystem")
        if cog:
            await cog.rollback_command(interaction)
        else:
            await interaction.response.send_message(
                "❌ Система откатов временно недоступна.",
                ephemeral=True
            )

    @discord.ui.button(label="📮 Заявка в семью", style=discord.ButtonStyle.secondary, custom_id="main_apply_family", row=1)
    async def apply_family(self, interaction: discord.Interaction, button: discord.ui.Button):
        try:
            dm = await interaction.user.create_dm()
            cog = interaction.client.get_cog("FamilyApplications")
            if not cog:
                await interaction.response.send_message(
                    "❌ Система заявок временно недоступна.",
                    ephemeral=True
                )
                return
            
            from cogs.family_applications import ApplicationSession, QUESTIONS
            cog.sessions[interaction.user.id] = ApplicationSession(
                guild_id=interaction.guild_id or 0,
                user_id=interaction.user.id,
            )
            
            await dm.send(
                "👋 Привет! Сейчас я задам несколько вопросов для заявки в семью.\n"
                "Отвечай **одним сообщением на каждый вопрос**.\n\n" + QUESTIONS[0]
            )
            await interaction.response.send_message(
                "✅ Я написал тебе в ЛС. Ответь там на вопросы по очереди!",
                ephemeral=True
            )
        except discord.Forbidden:
            await interaction.response.send_message(
                "❌ Не удалось отправить сообщение в ЛС. Разреши личные сообщения от участников сервера.",
                ephemeral=True,
            )

    @discord.ui.button(label="📊 Активные сборы", style=discord.ButtonStyle.secondary, custom_id="main_list_gathers", row=1)
    async def list_gathers(self, interaction: discord.Interaction, button: discord.ui.Button):
        cog = interaction.client.get_cog("CollectSystem")
        if cog:
            await cog.list_gatherings(interaction)
        else:
            await interaction.response.send_message(
                "❌ Система сборов временно недоступна.",
                ephemeral=True
            )

    @discord.ui.button(label="📤 Загрузить статистику", style=discord.ButtonStyle.primary, custom_id="main_upload_stats", row=2)
    async def upload_stats(self, interaction: discord.Interaction, button: discord.ui.Button):
        cog = interaction.client.get_cog("StatsTracker")
        if cog:
            from cogs.stats_tracker import StatsUploadModal
            modal = StatsUploadModal(cog)
            await interaction.response.send_modal(modal)
        else:
            await interaction.response.send_message(
                "❌ Система статистики временно недоступна.",
                ephemeral=True
            )

    @discord.ui.button(label="📊 Моя статистика", style=discord.ButtonStyle.secondary, custom_id="main_my_stats", row=2)
    async def my_stats(self, interaction: discord.Interaction, button: discord.ui.Button):
        cog = interaction.client.get_cog("StatsTracker")
        if cog:
            await cog.stats_view(interaction)
        else:
            await interaction.response.send_message(
                "❌ Система статистики временно недоступна.",
                ephemeral=True
            )

    @discord.ui.button(label="ℹ️ Помощь", style=discord.ButtonStyle.secondary, custom_id="main_help", row=2)
    async def help_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        embed = discord.Embed(
            title="📖 Справка по боту",
            description="Основные функции бота:",
            colour=discord.Colour.gold(),
        )
        
        embed.add_field(
            name="🏰 Система сборов",
            value=(
                "• Создавайте события и рейды\n"
                "• Управляйте участниками\n"
                "• Автоматические уведомления\n"
                "• Шаблоны для повторяющихся событий"
            ),
            inline=False
        )
        
        embed.add_field(
            name="🔄 Система откатов МП",
            value=(
                "• Подача жалоб на МП\n"
                "• Приватные ветки для каждого игрока\n"
                "• Защита от утечки информации\n"
                "• История всех сообщений"
            ),
            inline=False
        )
        
        embed.add_field(
            name="📮 Заявки в семью",
            value=(
                "• Автоматический опрос в ЛС\n"
                "• Удобная система проверки\n"
                "• Автоматическая выдача ролей\n"
                "• Логирование всех заявок"
            ),
            inline=False
        )
        
        embed.add_field(
            name="🎤 Временные войс-каналы",
            value=(
                "• Автоматическое создание каналов\n"
                "• Управление доступом и настройками\n"
                "• Авто-удаление пустых каналов"
            ),
            inline=False
        )
        
        embed.add_field(
            name="📊 Система статистики (НОВОЕ!)",
            value=(
                "• Загрузка статистики со скриншотов\n"
                "• Автоматическое распознавание данных\n"
                "• Таблица лидеров\n"
                "• История всех сессий\n"
                "• Персональная статистика каждого игрока"
            ),
            inline=False
        )
        
        embed.set_footer(text="Используйте /menu для вызова главного меню")
        await interaction.response.send_message(embed=embed, ephemeral=True)


class SettingsMenuView(discord.ui.View):
    """Меню настроек по категориям"""
    def __init__(self):
        super().__init__(timeout=180)

    @discord.ui.button(label="🎤 Голосовые каналы", style=discord.ButtonStyle.primary, custom_id="settings_voice", row=0)
    async def voice_settings(self, interaction: discord.Interaction, button: discord.ui.Button):
        embed = discord.Embed(
            title="🎤 Настройки голосовых каналов",
            description=(
                "Настройте канал, при входе в который будут создаваться\n"
                "временные приватные голосовые каналы для пользователей.\n\n"
                "**Что будет происходить:**\n"
                "• Пользователь заходит в канал-триггер\n"
                "• Автоматически создается личный канал\n"
                "• Пользователь становится владельцем\n"
                "• Канал удаляется когда опустеет"
            ),
            colour=discord.Colour.purple(),
        )
        await interaction.response.send_message(
            embed=embed,
            view=VoiceSettingsView(),
            ephemeral=True
        )

    @discord.ui.button(label="📮 Заявки в семью", style=discord.ButtonStyle.primary, custom_id="settings_family", row=0)
    async def family_settings(self, interaction: discord.Interaction, button: discord.ui.Button):
        embed = discord.Embed(
            title="📮 Настройки заявок в семью",
            description=(
                "Настройте каналы для логирования заявок.\n\n"
                "**Что настраивается:**\n"
                "• Канал для одобренных заявок\n"
                "• Канал для отклоненных заявок\n\n"
                "Также не забудьте настроить роли командой:\n"
                "`/setup_family_roles <роль_выдать> <роль_забрать>`"
            ),
            colour=discord.Colour.green(),
        )
        await interaction.response.send_message(
            embed=embed,
            view=FamilySettingsView(),
            ephemeral=True
        )

    @discord.ui.button(label="🏰 Система сборов", style=discord.ButtonStyle.primary, custom_id="settings_gather", row=0)
    async def gather_settings(self, interaction: discord.Interaction, button: discord.ui.Button):
        embed = discord.Embed(
            title="🏰 Настройки системы сборов",
            description=(
                "Система сборов не требует предварительной настройки!\n\n"
                "**Доступные функции:**\n"
                "• Создание сборов через главное меню\n"
                "• Просмотр активных сборов\n"
                "• Управление своими сборами\n"
                "• Шаблоны событий\n\n"
                "**Команды для администраторов:**\n"
                "`/gather_admin close <id>` - Закрыть сбор\n"
                "`/gather_admin stats` - Статистика\n"
                "`/gather_template create` - Создать шаблон"
            ),
            colour=discord.Colour.orange(),
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @discord.ui.button(label="📊 Статистика игроков", style=discord.ButtonStyle.primary, custom_id="settings_stats", row=1)
    async def stats_settings(self, interaction: discord.Interaction, button: discord.ui.Button):
        embed = discord.Embed(
            title="📊 Система статистики игроков",
            description=(
                "Система автоматического отслеживания статистики из скриншотов!\n\n"
                "**Возможности:**\n"
                "• Загрузка скриншотов со статистикой\n"
                "• Автоматическое распознавание данных\n"
                "• Персональная статистика каждого игрока\n"
                "• Таблица лидеров по различным параметрам\n"
                "• История всех сессий\n\n"
                "**Команды:**\n"
                "`/stats_upload` - Загрузить статистику\n"
                "`/stats_view [игрок]` - Просмотр статистики\n"
                "`/stats_leaderboard` - Таблица лидеров\n"
                "`/stats_sessions` - История сессий\n\n"
                "**Настройка каналов:**\n"
                "Настройте каналы для автоматической отправки таблиц\n\n"
                "**Как использовать:**\n"
                "1. Сделайте скриншот таблицы статистики\n"
                "2. Используйте `/stats_upload` или кнопку в меню\n"
                "3. Прикрепите скриншот\n"
                "4. Бот автоматически распознает и отправит таблицы!"
            ),
            colour=discord.Colour.purple(),
        )
        await interaction.response.send_message(
            embed=embed,
            view=StatsSettingsView(),
            ephemeral=True
        )

    @discord.ui.button(label="🔄 Откаты МП", style=discord.ButtonStyle.primary, custom_id="settings_rollback", row=1)
    async def rollback_settings(self, interaction: discord.Interaction, button: discord.ui.Button):
        embed = discord.Embed(
            title="🔄 Настройки откатов МП",
            description=(
                "Система откатов работает автоматически!\n\n"
                "**Как это работает:**\n"
                "• Пользователь создает откат через /rollback\n"
                "• Автоматически создается приватная ветка\n"
                "• Только пользователь и админы имеют доступ\n"
                "• Все сообщения сохраняются в БД\n\n"
                "**Команды для администраторов:**\n"
                "`/rollback_admin list` - Список откатов\n"
                "`/rollback_admin view <id>` - Просмотр\n"
                "`/rollback_admin assign <id> <admin>` - Назначить\n"
                "`/rollback_admin resolve <id>` - Решить\n"
                "`/rollback_admin stats` - Статистика"
            ),
            colour=discord.Colour.red(),
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @discord.ui.button(label="⬅️ Назад в главное меню", style=discord.ButtonStyle.danger, custom_id="settings_back", row=2)
    async def back(self, interaction: discord.Interaction, button: discord.ui.Button):
        embed = discord.Embed(
            title="🎮 Главное меню бота",
            description=(
                "Добро пожаловать в панель управления!\n\n"
                "Используйте кнопки ниже для доступа к функциям бота."
            ),
            colour=discord.Colour.blurple(),
        )
        await interaction.response.edit_message(embed=embed, view=MainMenuView())


class VoiceSettingsView(discord.ui.View):
    """Настройки голосовых каналов"""
    def __init__(self):
        super().__init__(timeout=120)

    @discord.ui.button(label="📝 Установить канал создания", style=discord.ButtonStyle.green, custom_id="voice_set_creation")
    async def set_creation(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message(
            "Выберите голосовой канал, который будет каналом создания временных комнат:",
            view=ChannelSelectView(setting_type="creation_channel"),
            ephemeral=True,
        )

    @discord.ui.button(label="⬅️ Назад", style=discord.ButtonStyle.secondary, custom_id="voice_back")
    async def back(self, interaction: discord.Interaction, button: discord.ui.Button):
        embed = discord.Embed(
            title="⚙️ Настройки каналов сервера",
            description=(
                "Выберите систему для настройки:\n\n"
                "🎤 **Временные голосовые каналы**\n"
                "📮 **Система заявок в семью**\n"
                "🏰 **Система сборов (События)**\n"
                "🔄 **Система откатов МП**\n\n"
                "_Настройте каналы для корректной работы всех функций_"
            ),
            colour=discord.Colour.blue(),
        )
        await interaction.response.edit_message(embed=embed, view=SettingsMenuView())


class FamilySettingsView(discord.ui.View):
    """Настройки заявок в семью"""
    def __init__(self):
        super().__init__(timeout=120)

    @discord.ui.button(label="✅ Канал одобренных заявок", style=discord.ButtonStyle.green, custom_id="family_approved", row=0)
    async def approved_channel(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message(
            "Выберите текстовый канал для логирования **одобренных** заявок:",
            view=ChannelSelectView(setting_type="log_approved_channel"),
            ephemeral=True,
        )

    @discord.ui.button(label="❌ Канал отклоненных заявок", style=discord.ButtonStyle.red, custom_id="family_rejected", row=0)
    async def rejected_channel(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message(
            "Выберите текстовый канал для логирования **отклоненных** заявок:",
            view=ChannelSelectView(setting_type="log_rejected_channel"),
            ephemeral=True,
        )

    @discord.ui.button(label="⬅️ Назад", style=discord.ButtonStyle.secondary, custom_id="family_back", row=1)
    async def back(self, interaction: discord.Interaction, button: discord.ui.Button):
        embed = discord.Embed(
            title="⚙️ Настройки каналов сервера",
            description=(
                "Выберите систему для настройки:\n\n"
                "🎤 **Временные голосовые каналы**\n"
                "📮 **Система заявок в семью**\n"
                "🏰 **Система сборов (События)**\n"
                "🔄 **Система откатов МП**\n\n"
                "_Настройте каналы для корректной работы всех функций_"
            ),
            colour=discord.Colour.blue(),
        )
        await interaction.response.edit_message(embed=embed, view=SettingsMenuView())


class StatsSettingsView(discord.ui.View):
    """Настройки каналов статистики"""
    def __init__(self):
        super().__init__(timeout=120)

    @discord.ui.button(label="📊 Канал локальных таблиц", style=discord.ButtonStyle.green, custom_id="stats_local", row=0)
    async def local_channel(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message(
            "Выберите текстовый канал для **локальных таблиц**:\n\n"
            "В этот канал будут отправляться таблицы по каждой отдельной сессии (скриншоту).",
            view=ChannelSelectView(setting_type="stats_local_channel"),
            ephemeral=True,
        )

    @discord.ui.button(label="🏆 Канал общей таблицы", style=discord.ButtonStyle.gold, custom_id="stats_global", row=0)
    async def global_channel(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message(
            "Выберите текстовый канал для **общей таблицы лидеров**:\n\n"
            "В этот канал будет отправляться обновленная таблица лидеров с суммарной статистикой всех игроков.",
            view=ChannelSelectView(setting_type="stats_global_channel"),
            ephemeral=True,
        )

    @discord.ui.button(label="⬅️ Назад", style=discord.ButtonStyle.secondary, custom_id="stats_back", row=1)
    async def back(self, interaction: discord.Interaction, button: discord.ui.Button):
        embed = discord.Embed(
            title="⚙️ Настройки каналов сервера",
            description=(
                "Выберите систему для настройки:\n\n"
                "🎤 **Временные голосовые каналы**\n"
                "📮 **Система заявок в семью**\n"
                "🏰 **Система сборов (События)**\n"
                "📊 **Система статистики игроков**\n"
                "🔄 **Система откатов МП**\n\n"
                "_Настройте каналы для корректной работы всех функций_"
            ),
            colour=discord.Colour.blue(),
        )
        await interaction.response.edit_message(embed=embed, view=SettingsMenuView())


class ChannelSelect(discord.ui.ChannelSelect):
    """Селектор каналов"""
    def __init__(self, setting_type: str):
        # Определяем тип канала по setting_type
        if "voice" in setting_type or "creation" in setting_type:
            channel_types = [discord.ChannelType.voice]
        else:
            channel_types = [discord.ChannelType.text]
        
        super().__init__(
            placeholder="Выберите канал…",
            min_values=1,
            max_values=1,
            channel_types=channel_types,
            custom_id=f"chselect:{setting_type}",
        )
        self.setting_type = setting_type

    async def callback(self, interaction: discord.Interaction):
        channel = self.values[0]
        await save_channel_setting(interaction, setting_type=self.setting_type, channel_id=channel.id)


class ChannelSelectView(discord.ui.View):
    """View с селектором каналов"""
    def __init__(self, setting_type: str):
        super().__init__(timeout=120)
        self.add_item(ChannelSelect(setting_type=setting_type))


async def save_channel_setting(interaction: discord.Interaction, setting_type: str, channel_id: int) -> None:
    """Сохранение настройки канала в БД"""
    if not interaction.guild_id:
        await interaction.response.send_message(
            "❌ Эта настройка доступна только на сервере.",
            ephemeral=True
        )
        return

    async with async_session() as db:
        # Удаляем старую настройку
        from sqlalchemy import delete
        stmt = delete(ChannelSettings).where(
            ChannelSettings.guild_id == interaction.guild_id,
            ChannelSettings.setting_type == setting_type
        )
        await db.execute(stmt)
        
        # Добавляем новую
        new_setting = ChannelSettings(
            guild_id=interaction.guild_id,
            setting_type=setting_type,
            channel_id=channel_id
        )
        db.add(new_setting)
        await db.commit()

    # Красивое название для пользователя
    setting_names = {
        "creation_channel": "🎤 Канал создания временных комнат",
        "log_approved_channel": "✅ Канал одобренных заявок",
        "log_rejected_channel": "❌ Канал отклоненных заявок",
        "stats_local_channel": "📊 Канал локальных таблиц",
        "stats_global_channel": "🏆 Канал общей таблицы лидеров",
    }
    
    setting_name = setting_names.get(setting_type, setting_type)
    
    embed = discord.Embed(
        title="✅ Настройка сохранена!",
        description=f"**{setting_name}**\nУстановлен канал: <#{channel_id}>",
        colour=discord.Colour.green(),
    )
    
    await interaction.response.send_message(embed=embed, ephemeral=True)


class InlineMenu(commands.Cog):
    """Главное меню бота с инлайн-кнопками"""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="menu", description="Открыть главное меню бота")
    async def menu(self, interaction: discord.Interaction):
        """Главная команда меню"""
        embed = discord.Embed(
            title="🎮 Главное меню бота",
            description=(
                "**Добро пожаловать в панель управления!**\n\n"
                "Используйте кнопки ниже для доступа к функциям бота:\n\n"
                "⚙️ **Настройки** - Настроить каналы и функции\n"
                "🏰 **Сборы** - Создать событие или рейд\n"
                "🔄 **Откаты** - Подать жалобу на МП\n"
                "📮 **Заявка** - Подать заявку в семью\n"
                "📊 **Статистика** - Ваша игровая статистика (НОВОЕ!)\n"
                "ℹ️ **Помощь** - Справка по функциям"
            ),
            colour=discord.Colour.blurple(),
        )
        embed.set_footer(text=f"Запросил: {interaction.user.name}", icon_url=interaction.user.avatar.url if interaction.user.avatar else None)
        
        view = MainMenuView()
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(InlineMenu(bot))

