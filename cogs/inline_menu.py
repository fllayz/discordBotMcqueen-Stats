import discord
from discord import app_commands
from discord.ext import commands


class MainMenuView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="📮 Заявка в семью", style=discord.ButtonStyle.primary, custom_id="main_apply_family")
    async def apply_family(self, interaction: discord.Interaction, button: discord.ui.Button):
        try:
            dm = await interaction.user.create_dm()
            await dm.send(
                "👋 Привет! Здесь будет диалог по шагам для подачи заявки.\n"
                "Пока что это заглушка, но вся логика собеседования будет строиться вокруг таких сообщений."
            )
            await interaction.response.send_message("Я написал тебе в ЛС для продолжения заявки.", ephemeral=True)
        except discord.Forbidden:
            await interaction.response.send_message(
                "Не удалось отправить сообщение в ЛС. Разреши личные сообщения от участников сервера.",
                ephemeral=True,
            )

    @discord.ui.button(label="📊 Мой прогресс", style=discord.ButtonStyle.secondary, custom_id="main_progress")
    async def my_progress(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message(
            "Здесь будет панель с твоим прогрессом по рангам, баллам и отчётам.", ephemeral=True
        )

    @discord.ui.button(label="🎧 Поддержка / откаты", style=discord.ButtonStyle.secondary, custom_id="main_support")
    async def support(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message(
            "Здесь появится интерфейс создания приватных веток для запросов в поддержку.", ephemeral=True
        )

    @discord.ui.button(label="🎮 Войс-комнаты", style=discord.ButtonStyle.secondary, custom_id="main_voice_rooms")
    async def voice_rooms(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message(
            "Здесь будет управление временными голосовыми комнатами через кнопки.", ephemeral=True
        )


class InlineMenu(commands.Cog):
    """Главное меню бота с инлайн-кнопками."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="menu", description="Открыть главное меню бота")
    async def menu(self, interaction: discord.Interaction):
        embed = discord.Embed(
            title="Главное меню",
            description=(
                "Выбери нужный раздел ниже.\n\n"
                "📮 Заявка в семью\n"
                "📊 Прогресс и ранги\n"
                "🎧 Поддержка и откаты\n"
                "🎮 Временные комнаты\n"
            ),
            colour=discord.Colour.blurple(),
        )
        view = MainMenuView()
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(InlineMenu(bot))

