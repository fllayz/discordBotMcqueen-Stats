import discord
from discord import app_commands
from discord.ext import commands


class TicketSystem(commands.Cog):
    """Скелет системы тикетов c кнопками и модалками."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="ticket_panel", description="Отправить панель создания тикетов")
    @app_commands.default_permissions(administrator=True)
    async def ticket_panel(self, interaction: discord.Interaction):
        view = TicketPanelView()
        embed = discord.Embed(
            title="Система тикетов",
            description="Нажмите кнопку ниже, чтобы открыть тикет.",
            colour=discord.Colour.blue(),
        )
        await interaction.response.send_message(embed=embed, view=view, ephemeral=False)


class TicketPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Открыть тикет", style=discord.ButtonStyle.green, custom_id="ticket_open")
    async def open_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message("Заглушка: здесь будет модалка создания тикета.", ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(TicketSystem(bot))
