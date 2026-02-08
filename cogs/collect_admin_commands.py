"""
Дополнительные административные команды для системы сборов.
Этот файл можно импортировать в collect_system.py для расширения функционала.
"""

import json
from datetime import datetime, timedelta
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands
from sqlalchemy import select, and_, func

from database.session import async_session
from database.models import Gathering, GatheringParticipant, GatheringTemplate


class CollectAdminCommands(commands.Cog):
    """Административные команды для управления сборами"""
    
    def __init__(self, bot: commands.Bot):
        self.bot = bot
    
    @app_commands.command(name="collect_close", description="Закрыть сбор вручную")
    @app_commands.describe(gathering_id="ID сбора для закрытия")
    @app_commands.default_permissions(administrator=True)
    async def collect_close(self, interaction: discord.Interaction, gathering_id: int):
        """Закрывает активный сбор"""
        async with async_session() as db:
            stmt = select(Gathering).where(
                and_(
                    Gathering.id == gathering_id,
                    Gathering.guild_id == interaction.guild_id
                )
            )
            result = await db.execute(stmt)
            gathering = result.scalar_one_or_none()
            
            if not gathering:
                await interaction.response.send_message(
                    f"❌ Сбор с ID `{gathering_id}` не найден!",
                    ephemeral=True
                )
                return
            
            if gathering.status == "closed":
                await interaction.response.send_message(
                    f"ℹ️ Сбор **{gathering.title}** уже закрыт!",
                    ephemeral=True
                )
                return
            
            # Закрываем сбор
            gathering.status = "closed"
            gathering.closed_at = datetime.utcnow()
            await db.commit()
            
            # Обновляем сообщение (если есть collect_system cog)
            collect_cog = self.bot.get_cog("CollectSystem")
            if collect_cog:
                await collect_cog.update_gathering_message(gathering, db)
            
            await interaction.response.send_message(
                f"✅ Сбор **{gathering.title}** (ID: `{gathering_id}`) закрыт!",
                ephemeral=True
            )
    
    @app_commands.command(name="collect_delete", description="Удалить сбор полностью")
    @app_commands.describe(gathering_id="ID сбора для удаления")
    @app_commands.default_permissions(administrator=True)
    async def collect_delete(self, interaction: discord.Interaction, gathering_id: int):
        """Удаляет сбор из базы данных"""
        async with async_session() as db:
            stmt = select(Gathering).where(
                and_(
                    Gathering.id == gathering_id,
                    Gathering.guild_id == interaction.guild_id
                )
            )
            result = await db.execute(stmt)
            gathering = result.scalar_one_or_none()
            
            if not gathering:
                await interaction.response.send_message(
                    f"❌ Сбор с ID `{gathering_id}` не найден!",
                    ephemeral=True
                )
                return
            
            title = gathering.title
            
            # Удаляем сбор (участники удалятся автоматически через CASCADE)
            await db.delete(gathering)
            await db.commit()
            
            # Пытаемся удалить сообщение
            if gathering.message_id and gathering.channel_id:
                try:
                    channel = self.bot.get_channel(gathering.channel_id)
                    if channel:
                        message = await channel.fetch_message(gathering.message_id)
                        await message.delete()
                except:
                    pass
            
            await interaction.response.send_message(
                f"✅ Сбор **{title}** (ID: `{gathering_id}`) удален!",
                ephemeral=True
            )
    
    @app_commands.command(name="collect_stats", description="Статистика по сборам сервера")
    async def collect_stats(self, interaction: discord.Interaction):
        """Показывает статистику сборов"""
        async with async_session() as db:
            guild_id = interaction.guild_id
            
            # Активные сборы
            stmt = select(func.count(Gathering.id)).where(
                and_(
                    Gathering.guild_id == guild_id,
                    Gathering.status == "active"
                )
            )
            result = await db.execute(stmt)
            active_count = result.scalar()
            
            # Закрытые сборы
            stmt = select(func.count(Gathering.id)).where(
                and_(
                    Gathering.guild_id == guild_id,
                    Gathering.status == "closed"
                )
            )
            result = await db.execute(stmt)
            closed_count = result.scalar()
            
            # Всего участников во всех активных сборах
            stmt = select(func.count(GatheringParticipant.id)).join(Gathering).where(
                and_(
                    Gathering.guild_id == guild_id,
                    Gathering.status == "active",
                    GatheringParticipant.status == "joined"
                )
            )
            result = await db.execute(stmt)
            total_participants = result.scalar()
            
            # Самый популярный сбор
            stmt = select(
                Gathering.title,
                func.count(GatheringParticipant.id).label("count")
            ).join(GatheringParticipant).where(
                and_(
                    Gathering.guild_id == guild_id,
                    Gathering.status == "active"
                )
            ).group_by(Gathering.id).order_by(func.count(GatheringParticipant.id).desc()).limit(1)
            
            result = await db.execute(stmt)
            popular = result.first()
            
            # Создаем embed
            embed = discord.Embed(
                title="📊 Статистика сборов",
                color=discord.Color.blue(),
                timestamp=datetime.utcnow()
            )
            
            embed.add_field(
                name="🟢 Активные сборы",
                value=str(active_count),
                inline=True
            )
            
            embed.add_field(
                name="⚫ Закрытые сборы",
                value=str(closed_count),
                inline=True
            )
            
            embed.add_field(
                name="👥 Всего участников",
                value=str(total_participants),
                inline=True
            )
            
            if popular:
                embed.add_field(
                    name="🏆 Самый популярный",
                    value=f"{popular[0]} ({popular[1]} участников)",
                    inline=False
                )
            
            embed.set_footer(text=f"Сервер: {interaction.guild.name}")
            
            await interaction.response.send_message(embed=embed, ephemeral=True)
    
    @app_commands.command(name="collect_export", description="Экспортировать список участников сбора")
    @app_commands.describe(gathering_id="ID сбора для экспорта")
    @app_commands.default_permissions(administrator=True)
    async def collect_export(self, interaction: discord.Interaction, gathering_id: int):
        """Экспортирует список участников в текстовый файл"""
        async with async_session() as db:
            # Получаем сбор
            stmt = select(Gathering).where(
                and_(
                    Gathering.id == gathering_id,
                    Gathering.guild_id == interaction.guild_id
                )
            )
            result = await db.execute(stmt)
            gathering = result.scalar_one_or_none()
            
            if not gathering:
                await interaction.response.send_message(
                    f"❌ Сбор с ID `{gathering_id}` не найден!",
                    ephemeral=True
                )
                return
            
            # Получаем участников
            stmt = select(GatheringParticipant).where(
                GatheringParticipant.gathering_id == gathering_id
            ).order_by(GatheringParticipant.status, GatheringParticipant.joined_at)
            
            result = await db.execute(stmt)
            participants = result.scalars().all()
            
            if not participants:
                await interaction.response.send_message(
                    f"ℹ️ В сборе **{gathering.title}** нет участников!",
                    ephemeral=True
                )
                return
            
            # Формируем текст
            lines = [
                f"Сбор: {gathering.title}",
                f"ID: {gathering.id}",
                f"Создан: {gathering.created_at.strftime('%d.%m.%Y %H:%M')}",
                f"Статус: {gathering.status}",
                "",
                "=" * 50,
                ""
            ]
            
            # Основной состав
            joined = [p for p in participants if p.status == "joined"]
            if joined:
                lines.append("👥 ОСНОВНОЙ СОСТАВ:")
                lines.append("-" * 50)
                for i, p in enumerate(joined, 1):
                    try:
                        user = await self.bot.fetch_user(p.user_id)
                        username = f"{user.name}#{user.discriminator}" if user.discriminator != "0" else user.name
                    except:
                        username = f"User ID: {p.user_id}"
                    
                    joined_time = p.joined_at.strftime('%d.%m.%Y %H:%M')
                    lines.append(f"{i}. {username} (присоединился: {joined_time})")
                lines.append("")
            
            # Резерв
            reserve = [p for p in participants if p.status == "reserve"]
            if reserve:
                lines.append("📋 РЕЗЕРВ:")
                lines.append("-" * 50)
                for i, p in enumerate(reserve, 1):
                    try:
                        user = await self.bot.fetch_user(p.user_id)
                        username = f"{user.name}#{user.discriminator}" if user.discriminator != "0" else user.name
                    except:
                        username = f"User ID: {p.user_id}"
                    
                    joined_time = p.joined_at.strftime('%d.%m.%Y %H:%M')
                    lines.append(f"{i}. {username} (присоединился: {joined_time})")
                lines.append("")
            
            # Итого
            lines.append("=" * 50)
            lines.append(f"Всего участников: {len(joined)}")
            lines.append(f"В резерве: {len(reserve)}")
            lines.append(f"Общее количество: {len(participants)}")
            
            # Создаем файл
            content = "\n".join(lines)
            file = discord.File(
                fp=content.encode('utf-8'),
                filename=f"gathering_{gathering_id}_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.txt"
            )
            
            await interaction.response.send_message(
                f"📄 Экспорт участников сбора **{gathering.title}**:",
                file=file,
                ephemeral=True
            )
    
    @app_commands.command(name="collect_edit", description="Редактировать название и описание сбора")
    @app_commands.describe(
        gathering_id="ID сбора",
        title="Новое название (опционально)",
        description="Новое описание (опционально)"
    )
    @app_commands.default_permissions(administrator=True)
    async def collect_edit(
        self,
        interaction: discord.Interaction,
        gathering_id: int,
        title: Optional[str] = None,
        description: Optional[str] = None
    ):
        """Редактирует сбор"""
        if not title and not description:
            await interaction.response.send_message(
                "❌ Укажите хотя бы одно поле для изменения!",
                ephemeral=True
            )
            return
        
        async with async_session() as db:
            stmt = select(Gathering).where(
                and_(
                    Gathering.id == gathering_id,
                    Gathering.guild_id == interaction.guild_id
                )
            )
            result = await db.execute(stmt)
            gathering = result.scalar_one_or_none()
            
            if not gathering:
                await interaction.response.send_message(
                    f"❌ Сбор с ID `{gathering_id}` не найден!",
                    ephemeral=True
                )
                return
            
            # Обновляем поля
            changes = []
            if title:
                old_title = gathering.title
                gathering.title = title
                changes.append(f"Название: `{old_title}` → `{title}`")
            
            if description:
                gathering.description = description
                changes.append(f"Описание обновлено")
            
            gathering.updated_at = datetime.utcnow()
            await db.commit()
            
            # Обновляем сообщение
            collect_cog = self.bot.get_cog("CollectSystem")
            if collect_cog:
                await collect_cog.update_gathering_message(gathering, db)
            
            changes_text = "\n".join(f"• {c}" for c in changes)
            await interaction.response.send_message(
                f"✅ Сбор обновлен!\n\n{changes_text}",
                ephemeral=True
            )
    
    @app_commands.command(name="collect_kick", description="Удалить участника из сбора")
    @app_commands.describe(
        gathering_id="ID сбора",
        user="Пользователь для удаления"
    )
    @app_commands.default_permissions(administrator=True)
    async def collect_kick(
        self,
        interaction: discord.Interaction,
        gathering_id: int,
        user: discord.Member
    ):
        """Удаляет участника из сбора"""
        async with async_session() as db:
            # Проверяем сбор
            stmt = select(Gathering).where(
                and_(
                    Gathering.id == gathering_id,
                    Gathering.guild_id == interaction.guild_id
                )
            )
            result = await db.execute(stmt)
            gathering = result.scalar_one_or_none()
            
            if not gathering:
                await interaction.response.send_message(
                    f"❌ Сбор с ID `{gathering_id}` не найден!",
                    ephemeral=True
                )
                return
            
            # Ищем участника
            stmt = select(GatheringParticipant).where(
                and_(
                    GatheringParticipant.gathering_id == gathering_id,
                    GatheringParticipant.user_id == user.id
                )
            )
            result = await db.execute(stmt)
            participant = result.scalar_one_or_none()
            
            if not participant:
                await interaction.response.send_message(
                    f"ℹ️ Пользователь {user.mention} не участвует в этом сборе!",
                    ephemeral=True
                )
                return
            
            # Удаляем
            await db.delete(participant)
            await db.commit()
            
            # Обновляем сообщение
            collect_cog = self.bot.get_cog("CollectSystem")
            if collect_cog:
                await collect_cog.update_gathering_message(gathering, db)
            
            await interaction.response.send_message(
                f"✅ Пользователь {user.mention} удален из сбора **{gathering.title}**!",
                ephemeral=True
            )


async def setup(bot: commands.Bot):
    await bot.add_cog(CollectAdminCommands(bot))
