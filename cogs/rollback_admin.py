"""
Административные команды для системы откатов
"""
import json
from datetime import datetime
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands
from sqlalchemy import select, and_, func

from database.session import async_session
from database.models import RollbackThread, RollbackReport, RollbackMessage, RollbackAuditLog


class RollbackAdminCommands(commands.GroupCog, name="rollback_admin"):
    """Административные команды для управления откатами"""
    
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        super().__init__()
    
    @app_commands.command(name="list", description="Список всех откатов")
    @app_commands.describe(
        status="Фильтр по статусу",
        user="Фильтр по пользователю"
    )
    @app_commands.default_permissions(administrator=True)
    async def list_reports(
        self,
        interaction: discord.Interaction,
        status: Optional[str] = None,
        user: Optional[discord.Member] = None
    ):
        """Показать список откатов"""
        async with async_session() as db:
            stmt = select(RollbackReport).where(
                RollbackReport.guild_id == interaction.guild_id
            )
            
            if status:
                stmt = stmt.where(RollbackReport.status == status)
            
            if user:
                stmt = stmt.where(RollbackReport.user_id == user.id)
            
            stmt = stmt.order_by(RollbackReport.created_at.desc()).limit(20)
            
            result = await db.execute(stmt)
            reports = result.scalars().all()
            
            if not reports:
                await interaction.response.send_message(
                    "📭 Откатов не найдено.",
                    ephemeral=True
                )
                return
            
            embed = discord.Embed(
                title="📋 Список откатов",
                color=discord.Color.blue()
            )
            
            for report in reports:
                from cogs.rollback_system import STATUS_EMOJI, REPORT_TYPES
                
                status_emoji = STATUS_EMOJI.get(report.status, "❓")
                type_label = REPORT_TYPES.get(report.report_type, "Неизвестно")
                
                user_mention = f"<@{report.user_id}>"
                value = f"**Тип:** {type_label}\n"
                value += f"**Статус:** {status_emoji} {report.status}\n"
                value += f"**Автор:** {user_mention}\n"
                value += f"**Создан:** <t:{int(report.created_at.timestamp())}:R>"
                
                embed.add_field(
                    name=f"ID {report.id}: {report.subject[:50]}",
                    value=value,
                    inline=False
                )
            
            await interaction.response.send_message(embed=embed, ephemeral=True)
    
    @app_commands.command(name="view", description="Просмотр отката")
    @app_commands.describe(report_id="ID отката")
    @app_commands.default_permissions(administrator=True)
    async def view_report(self, interaction: discord.Interaction, report_id: int):
        """Детальный просмотр отката"""
        async with async_session() as db:
            stmt = select(RollbackReport).where(
                and_(
                    RollbackReport.id == report_id,
                    RollbackReport.guild_id == interaction.guild_id
                )
            )
            result = await db.execute(stmt)
            report = result.scalar_one_or_none()
            
            if not report:
                await interaction.response.send_message(
                    "❌ Откат не найден!",
                    ephemeral=True
                )
                return
            
            # Получаем автора
            try:
                author = await self.bot.fetch_user(report.user_id)
            except:
                author = None
            
            # Получаем ветку
            stmt = select(RollbackThread).where(RollbackThread.id == report.thread_id)
            result = await db.execute(stmt)
            thread = result.scalar_one_or_none()
            
            from cogs.rollback_system import STATUS_EMOJI, PRIORITY_EMOJI, REPORT_TYPES
            
            type_label = REPORT_TYPES.get(report.report_type, "Неизвестно")
            status_emoji = STATUS_EMOJI.get(report.status, "❓")
            priority_emoji = PRIORITY_EMOJI.get(report.priority, "⚪")
            
            embed = discord.Embed(
                title=f"{type_label}",
                description=f"**{report.subject}**\n\n{report.description}",
                color=discord.Color.red() if report.priority == "urgent" else discord.Color.orange(),
                timestamp=report.created_at
            )
            
            embed.add_field(name="ID", value=f"`{report.id}`", inline=True)
            embed.add_field(name="Статус", value=f"{status_emoji} {report.status}", inline=True)
            embed.add_field(name="Приоритет", value=f"{priority_emoji} {report.priority}", inline=True)
            
            if author:
                embed.add_field(name="Автор", value=author.mention, inline=True)
            
            if report.reported_family:
                embed.add_field(name="Семья-нарушитель", value=report.reported_family, inline=True)
            
            if report.incident_location:
                embed.add_field(name="Место", value=report.incident_location, inline=True)
            
            if report.assigned_admin_id:
                embed.add_field(name="Ответственный", value=f"<@{report.assigned_admin_id}>", inline=True)
            
            if report.evidence_urls:
                embed.add_field(
                    name="Доказательства",
                    value=f"📸 Скриншотов: {report.screenshots_count}\n🎥 Видео: {report.videos_count}",
                    inline=True
                )
            
            if thread:
                embed.add_field(name="Ветка", value=f"<#{thread.thread_id}>", inline=True)
            
            if report.resolution:
                embed.add_field(
                    name="Решение",
                    value=report.resolution[:1024],
                    inline=False
                )
            
            if author:
                embed.set_footer(text=f"Автор: {author.name}", icon_url=author.avatar.url if author.avatar else None)
            
            await interaction.response.send_message(embed=embed, ephemeral=True)
    
    @app_commands.command(name="assign", description="Назначить ответственного за откат")
    @app_commands.describe(
        report_id="ID отката",
        admin="Администратор"
    )
    @app_commands.default_permissions(administrator=True)
    async def assign_report(
        self,
        interaction: discord.Interaction,
        report_id: int,
        admin: discord.Member
    ):
        """Назначить администратора ответственным за откат"""
        async with async_session() as db:
            stmt = select(RollbackReport).where(
                and_(
                    RollbackReport.id == report_id,
                    RollbackReport.guild_id == interaction.guild_id
                )
            )
            result = await db.execute(stmt)
            report = result.scalar_one_or_none()
            
            if not report:
                await interaction.response.send_message(
                    "❌ Откат не найден!",
                    ephemeral=True
                )
                return
            
            report.assigned_admin_id = admin.id
            report.status = "in_progress"
            report.updated_at = datetime.utcnow()
            await db.commit()
            
            # Логируем
            rollback_cog = self.bot.get_cog("RollbackSystem")
            if rollback_cog:
                await rollback_cog.log_action(
                    db, interaction.guild_id, interaction.user.id, "admin",
                    "assign_report", "report", report.id,
                    {"assigned_to": admin.id}
                )
            
            # Уведомляем в ветке
            stmt = select(RollbackThread).where(RollbackThread.id == report.thread_id)
            result = await db.execute(stmt)
            thread_db = result.scalar_one_or_none()
            
            if thread_db:
                try:
                    thread = await self.bot.fetch_channel(thread_db.thread_id)
                    if thread:
                        await thread.send(
                            f"👤 **Откат взят в работу**\n\n"
                            f"Ответственный администратор: {admin.mention}\n"
                            f"Статус изменен на: ⏳ in_progress"
                        )
                except:
                    pass
            
            await interaction.response.send_message(
                f"✅ Откат #{report_id} назначен на {admin.mention}",
                ephemeral=True
            )
    
    @app_commands.command(name="status", description="Изменить статус отката")
    @app_commands.describe(
        report_id="ID отката",
        status="Новый статус"
    )
    @app_commands.choices(status=[
        app_commands.Choice(name="🆕 Новый", value="new"),
        app_commands.Choice(name="⏳ В работе", value="in_progress"),
        app_commands.Choice(name="✅ Решен", value="resolved"),
        app_commands.Choice(name="❌ Отклонен", value="rejected"),
        app_commands.Choice(name="🔒 Закрыт", value="closed"),
    ])
    @app_commands.default_permissions(administrator=True)
    async def change_status(
        self,
        interaction: discord.Interaction,
        report_id: int,
        status: str
    ):
        """Изменить статус отката"""
        async with async_session() as db:
            stmt = select(RollbackReport).where(
                and_(
                    RollbackReport.id == report_id,
                    RollbackReport.guild_id == interaction.guild_id
                )
            )
            result = await db.execute(stmt)
            report = result.scalar_one_or_none()
            
            if not report:
                await interaction.response.send_message(
                    "❌ Откат не найден!",
                    ephemeral=True
                )
                return
            
            old_status = report.status
            report.status = status
            report.updated_at = datetime.utcnow()
            
            if status in ["resolved", "rejected", "closed"]:
                report.closed_at = datetime.utcnow()
            
            await db.commit()
            
            # Логируем
            rollback_cog = self.bot.get_cog("RollbackSystem")
            if rollback_cog:
                await rollback_cog.log_action(
                    db, interaction.guild_id, interaction.user.id, "admin",
                    "change_status", "report", report.id,
                    {"old_status": old_status, "new_status": status}
                )
            
            # Уведомляем в ветке
            stmt = select(RollbackThread).where(RollbackThread.id == report.thread_id)
            result = await db.execute(stmt)
            thread_db = result.scalar_one_or_none()
            
            if thread_db:
                try:
                    thread = await self.bot.fetch_channel(thread_db.thread_id)
                    if thread:
                        from cogs.rollback_system import STATUS_EMOJI
                        status_emoji = STATUS_EMOJI.get(status, "❓")
                        
                        await thread.send(
                            f"📝 **Статус изменен**\n\n"
                            f"Старый статус: {old_status}\n"
                            f"Новый статус: {status_emoji} {status}\n"
                            f"Изменил: {interaction.user.mention}"
                        )
                except:
                    pass
            
            await interaction.response.send_message(
                f"✅ Статус отката #{report_id} изменен на: {status}",
                ephemeral=True
            )
    
    @app_commands.command(name="priority", description="Изменить приоритет отката")
    @app_commands.describe(
        report_id="ID отката",
        priority="Новый приоритет"
    )
    @app_commands.choices(priority=[
        app_commands.Choice(name="🟢 Низкий", value="low"),
        app_commands.Choice(name="🟡 Обычный", value="normal"),
        app_commands.Choice(name="🟠 Высокий", value="high"),
        app_commands.Choice(name="🔴 Срочный", value="urgent"),
    ])
    @app_commands.default_permissions(administrator=True)
    async def change_priority(
        self,
        interaction: discord.Interaction,
        report_id: int,
        priority: str
    ):
        """Изменить приоритет отката"""
        async with async_session() as db:
            stmt = select(RollbackReport).where(
                and_(
                    RollbackReport.id == report_id,
                    RollbackReport.guild_id == interaction.guild_id
                )
            )
            result = await db.execute(stmt)
            report = result.scalar_one_or_none()
            
            if not report:
                await interaction.response.send_message(
                    "❌ Откат не найден!",
                    ephemeral=True
                )
                return
            
            old_priority = report.priority
            report.priority = priority
            report.updated_at = datetime.utcnow()
            await db.commit()
            
            # Логируем
            rollback_cog = self.bot.get_cog("RollbackSystem")
            if rollback_cog:
                await rollback_cog.log_action(
                    db, interaction.guild_id, interaction.user.id, "admin",
                    "change_priority", "report", report.id,
                    {"old_priority": old_priority, "new_priority": priority}
                )
            
            await interaction.response.send_message(
                f"✅ Приоритет отката #{report_id} изменен на: {priority}",
                ephemeral=True
            )
    
    @app_commands.command(name="resolve", description="Решить откат")
    @app_commands.describe(
        report_id="ID отката",
        resolution="Решение по откату"
    )
    @app_commands.default_permissions(administrator=True)
    async def resolve_report(
        self,
        interaction: discord.Interaction,
        report_id: int,
        resolution: str
    ):
        """Решить откат с указанием решения"""
        async with async_session() as db:
            stmt = select(RollbackReport).where(
                and_(
                    RollbackReport.id == report_id,
                    RollbackReport.guild_id == interaction.guild_id
                )
            )
            result = await db.execute(stmt)
            report = result.scalar_one_or_none()
            
            if not report:
                await interaction.response.send_message(
                    "❌ Откат не найден!",
                    ephemeral=True
                )
                return
            
            report.status = "resolved"
            report.resolution = resolution
            report.resolution_date = datetime.utcnow()
            report.closed_at = datetime.utcnow()
            report.updated_at = datetime.utcnow()
            await db.commit()
            
            # Логируем
            rollback_cog = self.bot.get_cog("RollbackSystem")
            if rollback_cog:
                await rollback_cog.log_action(
                    db, interaction.guild_id, interaction.user.id, "admin",
                    "resolve_report", "report", report.id,
                    {"resolution": resolution[:100]}
                )
            
            # Уведомляем в ветке
            stmt = select(RollbackThread).where(RollbackThread.id == report.thread_id)
            result = await db.execute(stmt)
            thread_db = result.scalar_one_or_none()
            
            if thread_db:
                try:
                    thread = await self.bot.fetch_channel(thread_db.thread_id)
                    if thread:
                        embed = discord.Embed(
                            title="✅ Откат решен",
                            description=resolution,
                            color=discord.Color.green(),
                            timestamp=datetime.utcnow()
                        )
                        embed.set_footer(text=f"Решение принял: {interaction.user.name}")
                        
                        await thread.send(
                            content=f"<@{report.user_id}>",
                            embed=embed
                        )
                except:
                    pass
            
            await interaction.response.send_message(
                f"✅ Откат #{report_id} решен!",
                ephemeral=True
            )
    
    @app_commands.command(name="reject", description="Отклонить откат")
    @app_commands.describe(
        report_id="ID отката",
        reason="Причина отклонения"
    )
    @app_commands.default_permissions(administrator=True)
    async def reject_report(
        self,
        interaction: discord.Interaction,
        report_id: int,
        reason: str
    ):
        """Отклонить откат с указанием причины"""
        async with async_session() as db:
            stmt = select(RollbackReport).where(
                and_(
                    RollbackReport.id == report_id,
                    RollbackReport.guild_id == interaction.guild_id
                )
            )
            result = await db.execute(stmt)
            report = result.scalar_one_or_none()
            
            if not report:
                await interaction.response.send_message(
                    "❌ Откат не найден!",
                    ephemeral=True
                )
                return
            
            report.status = "rejected"
            report.resolution = f"**ОТКЛОНЕНО**\n\n{reason}"
            report.resolution_date = datetime.utcnow()
            report.closed_at = datetime.utcnow()
            report.updated_at = datetime.utcnow()
            await db.commit()
            
            # Логируем
            rollback_cog = self.bot.get_cog("RollbackSystem")
            if rollback_cog:
                await rollback_cog.log_action(
                    db, interaction.guild_id, interaction.user.id, "admin",
                    "reject_report", "report", report.id,
                    {"reason": reason[:100]}
                )
            
            # Уведомляем в ветке
            stmt = select(RollbackThread).where(RollbackThread.id == report.thread_id)
            result = await db.execute(stmt)
            thread_db = result.scalar_one_or_none()
            
            if thread_db:
                try:
                    thread = await self.bot.fetch_channel(thread_db.thread_id)
                    if thread:
                        embed = discord.Embed(
                            title="❌ Откат отклонен",
                            description=reason,
                            color=discord.Color.red(),
                            timestamp=datetime.utcnow()
                        )
                        embed.set_footer(text=f"Отклонил: {interaction.user.name}")
                        
                        await thread.send(
                            content=f"<@{report.user_id}>",
                            embed=embed
                        )
                except:
                    pass
            
            await interaction.response.send_message(
                f"❌ Откат #{report_id} отклонен.",
                ephemeral=True
            )
    
    @app_commands.command(name="stats", description="Статистика по откатам")
    @app_commands.default_permissions(administrator=True)
    async def rollback_stats(self, interaction: discord.Interaction):
        """Показать статистику по откатам"""
        async with async_session() as db:
            # Общая статистика
            stmt = select(func.count(RollbackReport.id)).where(
                RollbackReport.guild_id == interaction.guild_id
            )
            total_count = (await db.execute(stmt)).scalar()
            
            # По статусам
            stats_by_status = {}
            for status in ["new", "in_progress", "resolved", "rejected", "closed"]:
                stmt = select(func.count(RollbackReport.id)).where(
                    and_(
                        RollbackReport.guild_id == interaction.guild_id,
                        RollbackReport.status == status
                    )
                )
                count = (await db.execute(stmt)).scalar()
                stats_by_status[status] = count
            
            # По типам
            stats_by_type = {}
            from cogs.rollback_system import REPORT_TYPES
            for report_type in REPORT_TYPES.keys():
                stmt = select(func.count(RollbackReport.id)).where(
                    and_(
                        RollbackReport.guild_id == interaction.guild_id,
                        RollbackReport.report_type == report_type
                    )
                )
                count = (await db.execute(stmt)).scalar()
                if count > 0:
                    stats_by_type[report_type] = count
            
            embed = discord.Embed(
                title="📊 Статистика системы откатов",
                color=discord.Color.blue(),
                timestamp=datetime.utcnow()
            )
            
            embed.add_field(
                name="Общая информация",
                value=f"**Всего откатов:** {total_count}",
                inline=False
            )
            
            from cogs.rollback_system import STATUS_EMOJI
            status_text = "\n".join([
                f"{STATUS_EMOJI.get(status, '❓')} **{status}:** {count}"
                for status, count in stats_by_status.items()
            ])
            embed.add_field(
                name="По статусам",
                value=status_text,
                inline=False
            )
            
            if stats_by_type:
                type_text = "\n".join([
                    f"{REPORT_TYPES[rtype]}: {count}"
                    for rtype, count in stats_by_type.items()
                ])
                embed.add_field(
                    name="По типам",
                    value=type_text,
                    inline=False
                )
            
            await interaction.response.send_message(embed=embed, ephemeral=True)
    
    @app_commands.command(name="history", description="История сообщений в откате")
    @app_commands.describe(report_id="ID отката")
    @app_commands.default_permissions(administrator=True)
    async def message_history(self, interaction: discord.Interaction, report_id: int):
        """Просмотреть всю историю сообщений (анти-слив)"""
        async with async_session() as db:
            stmt = select(RollbackReport).where(
                and_(
                    RollbackReport.id == report_id,
                    RollbackReport.guild_id == interaction.guild_id
                )
            )
            result = await db.execute(stmt)
            report = result.scalar_one_or_none()
            
            if not report:
                await interaction.response.send_message(
                    "❌ Откат не найден!",
                    ephemeral=True
                )
                return
            
            # Получаем все сообщения
            stmt = select(RollbackMessage).where(
                RollbackMessage.report_id == report_id
            ).order_by(RollbackMessage.created_at)
            result = await db.execute(stmt)
            messages = result.scalars().all()
            
            if not messages:
                await interaction.response.send_message(
                    "ℹ️ История сообщений пуста.",
                    ephemeral=True
                )
                return
            
            # Формируем текстовый файл
            lines = [
                f"История сообщений отката #{report_id}",
                f"Тема: {report.subject}",
                f"",
                "=" * 80,
                ""
            ]
            
            for msg in messages:
                timestamp = msg.created_at.strftime('%d.%m.%Y %H:%M:%S')
                author_label = "👤 Пользователь" if msg.author_role == "user" else "👮 Администратор"
                
                lines.append(f"[{timestamp}] {author_label} (ID: {msg.author_id})")
                lines.append(f"Message ID: {msg.message_id}")
                lines.append("")
                lines.append(msg.content)
                
                if msg.attachments:
                    attachments_data = json.loads(msg.attachments)
                    lines.append("")
                    lines.append("Вложения:")
                    for att in attachments_data:
                        lines.append(f"  - {att['filename']} ({att['size']} bytes)")
                        lines.append(f"    URL: {att['url']}")
                
                if msg.is_edited:
                    lines.append("")
                    lines.append(f"⚠️ Сообщение было отредактировано")
                    if msg.original_content:
                        lines.append(f"Оригинальный текст: {msg.original_content}")
                
                if msg.is_deleted:
                    lines.append(f"🗑️ Сообщение было удалено {msg.deleted_at}")
                
                lines.append("")
                lines.append("-" * 80)
                lines.append("")
            
            # Создаем файл
            content = "\n".join(lines)
            file = discord.File(
                fp=discord.utils.StringIO(content),
                filename=f"rollback_{report_id}_history.txt"
            )
            
            await interaction.response.send_message(
                f"📄 История сообщений отката #{report_id}",
                file=file,
                ephemeral=True
            )


async def setup(bot: commands.Bot):
    await bot.add_cog(RollbackAdminCommands(bot))
