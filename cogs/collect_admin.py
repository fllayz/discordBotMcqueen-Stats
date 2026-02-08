"""
Административные команды для системы сборов
"""
import json
from datetime import datetime
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands
from sqlalchemy import select, and_, func

from database.session import async_session
from database.models import Gathering, GatheringParticipant, GatheringTemplate


class GatheringAdminCommands(commands.GroupCog, name="gather_admin"):
    """Административные команды для управления сборами"""
    
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        super().__init__()
    
    @app_commands.command(name="close", description="Закрыть активный сбор")
    @app_commands.describe(gathering_id="ID сбора для закрытия")
    @app_commands.default_permissions(administrator=True)
    async def close_gathering(self, interaction: discord.Interaction, gathering_id: int):
        """Закрыть сбор вручную"""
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
                    "❌ Сбор не найден или не принадлежит этому серверу!",
                    ephemeral=True
                )
                return
            
            if gathering.status == "closed":
                await interaction.response.send_message(
                    "ℹ️ Этот сбор уже закрыт!",
                    ephemeral=True
                )
                return
            
            gathering.status = "closed"
            gathering.closed_at = datetime.utcnow()
            await db.commit()
            
            # Обновляем сообщение
            if gathering.message_id and gathering.channel_id:
                try:
                    channel = self.bot.get_channel(gathering.channel_id)
                    if channel:
                        message = await channel.fetch_message(gathering.message_id)
                        
                        # Получаем cog для обновления embed
                        collect_cog = self.bot.get_cog("CollectSystem")
                        if collect_cog:
                            embed, view = await collect_cog.create_gathering_embed(gathering, db)
                            await message.edit(embed=embed, view=None)  # Убираем кнопки
                except:
                    pass
            
            await interaction.response.send_message(
                f"✅ Сбор **{gathering.title}** (ID: {gathering_id}) закрыт!",
                ephemeral=True
            )
    
    @app_commands.command(name="delete", description="Удалить сбор")
    @app_commands.describe(gathering_id="ID сбора для удаления")
    @app_commands.default_permissions(administrator=True)
    async def delete_gathering(self, interaction: discord.Interaction, gathering_id: int):
        """Удалить сбор полностью"""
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
                    "❌ Сбор не найден или не принадлежит этому серверу!",
                    ephemeral=True
                )
                return
            
            title = gathering.title
            
            # Удаляем сообщение если есть
            if gathering.message_id and gathering.channel_id:
                try:
                    channel = self.bot.get_channel(gathering.channel_id)
                    if channel:
                        message = await channel.fetch_message(gathering.message_id)
                        await message.delete()
                except:
                    pass
            
            # Удаляем из БД (участники удалятся автоматически через CASCADE)
            await db.delete(gathering)
            await db.commit()
            
            await interaction.response.send_message(
                f"✅ Сбор **{title}** (ID: {gathering_id}) удален!",
                ephemeral=True
            )
    
    @app_commands.command(name="edit", description="Редактировать сбор")
    @app_commands.describe(
        gathering_id="ID сбора для редактирования",
        title="Новое название (опционально)",
        description="Новое описание (опционально)",
        max_participants="Новый лимит участников (опционально)"
    )
    @app_commands.default_permissions(administrator=True)
    async def edit_gathering(
        self,
        interaction: discord.Interaction,
        gathering_id: int,
        title: Optional[str] = None,
        description: Optional[str] = None,
        max_participants: Optional[int] = None
    ):
        """Редактировать параметры сбора"""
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
                    "❌ Сбор не найден или не принадлежит этому серверу!",
                    ephemeral=True
                )
                return
            
            changes = []
            
            if title:
                gathering.title = title
                changes.append(f"Название: **{title}**")
            
            if description:
                gathering.description = description
                changes.append(f"Описание обновлено")
            
            if max_participants is not None:
                gathering.max_participants = max_participants if max_participants > 0 else None
                changes.append(f"Лимит участников: **{max_participants if max_participants > 0 else 'без лимита'}**")
            
            if not changes:
                await interaction.response.send_message(
                    "ℹ️ Не указано ни одного изменения!",
                    ephemeral=True
                )
                return
            
            gathering.updated_at = datetime.utcnow()
            await db.commit()
            
            # Обновляем сообщение
            if gathering.message_id and gathering.channel_id:
                try:
                    channel = self.bot.get_channel(gathering.channel_id)
                    if channel:
                        message = await channel.fetch_message(gathering.message_id)
                        collect_cog = self.bot.get_cog("CollectSystem")
                        if collect_cog:
                            embed, view = await collect_cog.create_gathering_embed(gathering, db)
                            await message.edit(embed=embed, view=view)
                except:
                    pass
            
            changes_text = "\n".join(changes)
            await interaction.response.send_message(
                f"✅ Сбор **{gathering.title}** обновлен!\n\n{changes_text}",
                ephemeral=True
            )
    
    @app_commands.command(name="stats", description="Статистика по сборам")
    @app_commands.default_permissions(administrator=True)
    async def gathering_stats(self, interaction: discord.Interaction):
        """Показать статистику по сборам на сервере"""
        async with async_session() as db:
            # Общая статистика
            stmt = select(func.count(Gathering.id)).where(
                Gathering.guild_id == interaction.guild_id
            )
            total_count = (await db.execute(stmt)).scalar()
            
            # Активные сборы
            stmt = select(func.count(Gathering.id)).where(
                and_(
                    Gathering.guild_id == interaction.guild_id,
                    Gathering.status == "active"
                )
            )
            active_count = (await db.execute(stmt)).scalar()
            
            # Закрытые сборы
            stmt = select(func.count(Gathering.id)).where(
                and_(
                    Gathering.guild_id == interaction.guild_id,
                    Gathering.status == "closed"
                )
            )
            closed_count = (await db.execute(stmt)).scalar()
            
            # Общее количество участников
            stmt = select(func.count(GatheringParticipant.id)).join(Gathering).where(
                Gathering.guild_id == interaction.guild_id
            )
            total_participants = (await db.execute(stmt)).scalar()
            
            # Популярные категории
            stmt = select(
                Gathering.category,
                func.count(Gathering.id).label('count')
            ).where(
                Gathering.guild_id == interaction.guild_id
            ).group_by(Gathering.category).order_by(func.count(Gathering.id).desc()).limit(5)
            
            result = await db.execute(stmt)
            popular_categories = result.all()
            
            embed = discord.Embed(
                title="📊 Статистика системы сборов",
                color=discord.Color.blue(),
                timestamp=datetime.utcnow()
            )
            
            embed.add_field(
                name="Общая информация",
                value=f"**Всего сборов:** {total_count}\n"
                      f"**Активных:** {active_count}\n"
                      f"**Закрытых:** {closed_count}\n"
                      f"**Всего участий:** {total_participants}",
                inline=False
            )
            
            if popular_categories:
                from cogs.collect_system import CATEGORIES
                categories_dict = dict(CATEGORIES)
                
                categories_text = "\n".join([
                    f"{categories_dict.get(cat, cat)}: {count}"
                    for cat, count in popular_categories
                ])
                
                embed.add_field(
                    name="Популярные категории",
                    value=categories_text,
                    inline=False
                )
            
            await interaction.response.send_message(embed=embed, ephemeral=True)
    
    @app_commands.command(name="export", description="Экспортировать список участников сбора")
    @app_commands.describe(gathering_id="ID сбора")
    @app_commands.default_permissions(administrator=True)
    async def export_participants(self, interaction: discord.Interaction, gathering_id: int):
        """Экспортировать участников в текстовый файл"""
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
                    "❌ Сбор не найден!",
                    ephemeral=True
                )
                return
            
            # Получаем участников
            stmt = select(GatheringParticipant).where(
                GatheringParticipant.gathering_id == gathering_id
            )
            result = await db.execute(stmt)
            participants = result.scalars().all()
            
            if not participants:
                await interaction.response.send_message(
                    "ℹ️ В сборе нет участников!",
                    ephemeral=True
                )
                return
            
            # Формируем текстовый файл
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
                lines.append(f"ОСНОВНОЙ СОСТАВ ({len(joined)}):")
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
                lines.append(f"РЕЗЕРВ ({len(reserve)}):")
                lines.append("-" * 50)
                for i, p in enumerate(reserve, 1):
                    try:
                        user = await self.bot.fetch_user(p.user_id)
                        username = f"{user.name}#{user.discriminator}" if user.discriminator != "0" else user.name
                    except:
                        username = f"User ID: {p.user_id}"
                    
                    joined_time = p.joined_at.strftime('%d.%m.%Y %H:%M')
                    lines.append(f"{i}. {username} (присоединился: {joined_time})")
            
            # Создаем файл
            content = "\n".join(lines)
            file = discord.File(
                fp=discord.utils.StringIO(content),
                filename=f"gathering_{gathering_id}_participants.txt"
            )
            
            await interaction.response.send_message(
                f"📄 Экспорт участников сбора **{gathering.title}**",
                file=file,
                ephemeral=True
            )
    
    @app_commands.command(name="kick", description="Исключить участника из сбора")
    @app_commands.describe(
        gathering_id="ID сбора",
        user="Пользователь для исключения"
    )
    @app_commands.default_permissions(administrator=True)
    async def kick_participant(
        self,
        interaction: discord.Interaction,
        gathering_id: int,
        user: discord.Member
    ):
        """Исключить участника из сбора"""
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
                    "❌ Сбор не найден!",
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
                    f"ℹ️ {user.mention} не участвует в этом сборе!",
                    ephemeral=True
                )
                return
            
            # Удаляем участника
            await db.delete(participant)
            await db.commit()
            
            # Обновляем embed
            collect_cog = self.bot.get_cog("CollectSystem")
            if collect_cog and gathering.message_id and gathering.channel_id:
                try:
                    channel = self.bot.get_channel(gathering.channel_id)
                    if channel:
                        message = await channel.fetch_message(gathering.message_id)
                        embed, view = await collect_cog.create_gathering_embed(gathering, db)
                        await message.edit(embed=embed, view=view)
                except:
                    pass
            
            await interaction.response.send_message(
                f"✅ {user.mention} исключен из сбора **{gathering.title}**!",
                ephemeral=True
            )


    @app_commands.command(name="notify", description="Уведомить всех участников сбора")
    @app_commands.describe(
        gathering_id="ID сбора",
        message="Сообщение для участников"
    )
    @app_commands.default_permissions(administrator=True)
    async def notify_participants(
        self,
        interaction: discord.Interaction,
        gathering_id: int,
        message: str
    ):
        """Отправить уведомление всем участникам сбора"""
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
                    "❌ Сбор не найден!",
                    ephemeral=True
                )
                return
            
            # Получаем участников
            stmt = select(GatheringParticipant).where(
                and_(
                    GatheringParticipant.gathering_id == gathering_id,
                    GatheringParticipant.status == "joined"
                )
            )
            result = await db.execute(stmt)
            participants = result.scalars().all()
            
            if not participants:
                await interaction.response.send_message(
                    "ℹ️ В сборе нет участников!",
                    ephemeral=True
                )
                return
            
            # Формируем упоминания
            mentions = " ".join([f"<@{p.user_id}>" for p in participants])
            
            embed = discord.Embed(
                title=f"📢 Уведомление: {gathering.title}",
                description=message,
                color=discord.Color.orange(),
                timestamp=datetime.utcnow()
            )
            
            embed.set_footer(text=f"От организатора: {interaction.user.name}")
            
            await interaction.response.send_message(
                f"✅ Уведомление отправлено {len(participants)} участникам!",
                ephemeral=True
            )
            
            # Отправляем уведомление в канал
            await interaction.channel.send(
                content=mentions,
                embed=embed
            )


async def setup(bot: commands.Bot):
    await bot.add_cog(GatheringAdminCommands(bot))
