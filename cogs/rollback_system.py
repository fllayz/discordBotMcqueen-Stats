"""
Система откатов МП с приватными ветками и анти-сливом
"""
import json
from datetime import datetime
from typing import Optional, Dict

import discord
from discord import app_commands
from discord.ext import commands
from sqlalchemy import select, and_

from database.session import async_session
from database.models import RollbackThread, RollbackReport, RollbackMessage, RollbackAuditLog


REPORT_TYPES = {
    "mp_rollback": "📋 Откат от МП",
    "punishment": "⚖️ Несправедливое наказание",
    "unfair_action": "❌ Нечестные действия",
    "bug_exploit": "🐛 Использование багов",
    "other": "❓ Другое",
}

STATUS_EMOJI = {
    "new": "🆕",
    "in_progress": "⏳",
    "resolved": "✅",
    "rejected": "❌",
    "closed": "🔒",
}

PRIORITY_EMOJI = {
    "low": "🟢",
    "normal": "🟡",
    "high": "🟠",
    "urgent": "🔴",
}


class RollbackCreateModal(discord.ui.Modal, title="Создание отката"):
    """Модальное окно для создания отката"""
    
    subject_input = discord.ui.TextInput(
        label="Тема отката",
        placeholder="Кратко опишите суть проблемы",
        required=True,
        max_length=255,
    )
    
    description_input = discord.ui.TextInput(
        label="Подробное описание",
        style=discord.TextStyle.paragraph,
        placeholder="Опишите ситуацию подробно: что произошло, когда, где, кто участвовал",
        required=True,
        max_length=2000,
    )
    
    reported_family_input = discord.ui.TextInput(
        label="Семья-нарушитель (если есть)",
        placeholder="Название семьи",
        required=False,
        max_length=255,
    )
    
    incident_location_input = discord.ui.TextInput(
        label="Место происшествия",
        placeholder="Например: район Вайнвуд, возле банка",
        required=False,
        max_length=255,
    )
    
    def __init__(self, cog: "RollbackSystem", report_type: str):
        super().__init__()
        self.cog = cog
        self.report_type = report_type
    
    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        # Создаем или получаем приватную ветку пользователя
        thread = await self.cog.get_or_create_thread(interaction.user, interaction.guild)
        
        if not thread:
            await interaction.followup.send(
                "❌ Не удалось создать приватную ветку. Обратитесь к администрации.",
                ephemeral=True
            )
            return
        
        # Создаем репорт в БД
        async with async_session() as db:
            # Получаем thread из БД
            stmt = select(RollbackThread).where(
                RollbackThread.thread_id == thread.id
            )
            result = await db.execute(stmt)
            db_thread = result.scalar_one_or_none()
            
            if not db_thread:
                await interaction.followup.send(
                    "❌ Ошибка при создании отката. Попробуйте снова.",
                    ephemeral=True
                )
                return
            
            # Создаем новый репорт
            new_report = RollbackReport(
                thread_id=db_thread.id,
                guild_id=interaction.guild_id,
                user_id=interaction.user.id,
                report_type=self.report_type,
                subject=self.subject_input.value,
                description=self.description_input.value,
                reported_family=self.reported_family_input.value or None,
                incident_location=self.incident_location_input.value or None,
                status="new",
                priority="normal",
            )
            
            db.add(new_report)
            await db.commit()
            await db.refresh(new_report)
            
            # Логируем действие
            await self.cog.log_action(
                db, interaction.guild_id, interaction.user.id, "user",
                "create_report", "report", new_report.id,
                {"subject": new_report.subject}
            )
            
            # Отправляем сообщение в ветку
            embed = await self.cog.create_report_embed(new_report, interaction.user)
            view = RollbackReportView(self.cog, new_report.id)
            
            message = await thread.send(
                content=f"{interaction.user.mention} создал новый откат:",
                embed=embed,
                view=view
            )
            
            # Сохраняем сообщение в БД для анти-слива
            await self.cog.save_message(db, new_report.id, message, interaction.user, "user")
            
        await interaction.followup.send(
            f"✅ Откат создан!\n\nВаша приватная ветка: {thread.mention}\n"
            f"ID отката: `{new_report.id}`",
            ephemeral=True
        )


class RollbackReportView(discord.ui.View):
    """View для управления репортом"""
    
    def __init__(self, cog: "RollbackSystem", report_id: int):
        super().__init__(timeout=None)
        self.cog = cog
        self.report_id = report_id
        
        # Custom IDs для persistence
        self.add_evidence_button.custom_id = f"rb_add_evidence_{report_id}"
        self.update_button.custom_id = f"rb_update_{report_id}"
        self.close_button.custom_id = f"rb_close_{report_id}"
    
    @discord.ui.button(label="📎 Добавить доказательства", style=discord.ButtonStyle.primary, custom_id="add_evidence")
    async def add_evidence_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message(
            "**Прикрепите файлы (скриншоты/видео) к следующему сообщению в этой ветке.**\n\n"
            "Все прикрепленные файлы будут сохранены как доказательства к вашему откату.",
            ephemeral=True
        )
    
    @discord.ui.button(label="✏️ Дополнить", style=discord.ButtonStyle.secondary, custom_id="update")
    async def update_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        modal = RollbackUpdateModal(self.cog, self.report_id)
        await interaction.response.send_modal(modal)
    
    @discord.ui.button(label="🔒 Закрыть", style=discord.ButtonStyle.danger, custom_id="close")
    async def close_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        async with async_session() as db:
            stmt = select(RollbackReport).where(RollbackReport.id == self.report_id)
            result = await db.execute(stmt)
            report = result.scalar_one_or_none()
            
            if not report:
                await interaction.response.send_message("❌ Откат не найден!", ephemeral=True)
                return
            
            # Только автор или админ может закрыть
            is_admin = interaction.user.guild_permissions.administrator
            is_author = report.user_id == interaction.user.id
            
            if not (is_admin or is_author):
                await interaction.response.send_message(
                    "❌ Только автор отката или администратор может его закрыть!",
                    ephemeral=True
                )
                return
            
            report.status = "closed"
            report.closed_at = datetime.utcnow()
            await db.commit()
            
            await self.cog.log_action(
                db, interaction.guild_id, interaction.user.id,
                "admin" if is_admin else "user",
                "close_report", "report", report.id, None
            )
            
            await interaction.response.send_message(
                f"🔒 Откат закрыт {'администратором' if is_admin else 'автором'}.",
                ephemeral=False
            )


class RollbackUpdateModal(discord.ui.Modal, title="Дополнение к откату"):
    """Модальное окно для дополнения информации"""
    
    additional_info = discord.ui.TextInput(
        label="Дополнительная информация",
        style=discord.TextStyle.paragraph,
        placeholder="Добавьте дополнительные детали, новые факты и т.д.",
        required=True,
        max_length=2000,
    )
    
    def __init__(self, cog: "RollbackSystem", report_id: int):
        super().__init__()
        self.cog = cog
        self.report_id = report_id
    
    async def on_submit(self, interaction: discord.Interaction):
        async with async_session() as db:
            stmt = select(RollbackReport).where(RollbackReport.id == self.report_id)
            result = await db.execute(stmt)
            report = result.scalar_one_or_none()
            
            if not report:
                await interaction.response.send_message("❌ Откат не найден!", ephemeral=True)
                return
            
            # Добавляем информацию к описанию
            report.description += f"\n\n**Дополнение ({datetime.utcnow().strftime('%d.%m.%Y %H:%M')}):**\n{self.additional_info.value}"
            report.updated_at = datetime.utcnow()
            await db.commit()
            
            await self.cog.log_action(
                db, interaction.guild_id, interaction.user.id, "user",
                "update_report", "report", report.id, None
            )
            
            await interaction.response.send_message(
                "✅ Информация добавлена к откату!",
                ephemeral=True
            )


class RollbackStartView(discord.ui.View):
    """Стартовое меню для выбора типа отката"""
    
    def __init__(self, cog: "RollbackSystem"):
        super().__init__(timeout=None)
        self.cog = cog
        
        # Создаем селект с типами откатов
        options = [
            discord.SelectOption(
                label=label,
                value=value,
                emoji=label.split()[0]
            )
            for value, label in REPORT_TYPES.items()
        ]
        
        self.type_select = discord.ui.Select(
            placeholder="Выберите тип отката",
            options=options,
            custom_id="rollback_type_select"
        )
        self.type_select.callback = self.type_callback
        self.add_item(self.type_select)
    
    async def type_callback(self, interaction: discord.Interaction):
        report_type = self.type_select.values[0]
        modal = RollbackCreateModal(self.cog, report_type)
        await interaction.response.send_modal(modal)


class RollbackSystem(commands.Cog):
    """Система откатов МП с приватными ветками"""
    
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        # Канал для создания приватных веток
        self.rollback_category_id: Optional[int] = None
    
    async def cog_load(self):
        """Загружаем настройки при старте"""
        # TODO: Загружать из БД или конфига
        pass
    
    async def get_or_create_thread(
        self,
        user: discord.Member,
        guild: discord.Guild
    ) -> Optional[discord.Thread]:
        """Получить или создать приватную ветку для пользователя"""
        async with async_session() as db:
            # Проверяем, есть ли уже активная ветка
            stmt = select(RollbackThread).where(
                and_(
                    RollbackThread.guild_id == guild.id,
                    RollbackThread.user_id == user.id,
                    RollbackThread.is_active == True
                )
            )
            result = await db.execute(stmt)
            existing_thread = result.scalar_one_or_none()
            
            if existing_thread:
                try:
                    thread = await self.bot.fetch_channel(existing_thread.thread_id)
                    if thread and isinstance(thread, discord.Thread):
                        return thread
                except:
                    # Ветка удалена, помечаем как неактивную
                    existing_thread.is_active = False
                    await db.commit()
            
            # Создаем новую ветку
            # Находим канал для откатов
            rollback_channel = None
            for channel in guild.text_channels:
                if "откат" in channel.name.lower() or "rollback" in channel.name.lower():
                    rollback_channel = channel
                    break
            
            if not rollback_channel:
                # Используем системный канал или первый доступный
                rollback_channel = guild.system_channel or guild.text_channels[0]
            
            # Создаем приватную ветку
            thread = await rollback_channel.create_thread(
                name=f"🔒 Откат - {user.name}",
                auto_archive_duration=10080,  # 7 дней
                type=discord.ChannelType.private_thread,
                invitable=False
            )
            
            # Добавляем пользователя в ветку
            await thread.add_user(user)
            
            # Добавляем администраторов
            for member in guild.members:
                if member.guild_permissions.administrator and not member.bot:
                    try:
                        await thread.add_user(member)
                    except:
                        pass
            
            # Сохраняем в БД
            new_thread = RollbackThread(
                guild_id=guild.id,
                user_id=user.id,
                thread_id=thread.id,
                parent_channel_id=rollback_channel.id,
                is_active=True,
            )
            db.add(new_thread)
            await db.commit()
            
            # Отправляем приветственное сообщение
            embed = discord.Embed(
                title="🔒 Приватная ветка для откатов",
                description=f"Добро пожаловать, {user.mention}!\n\n"
                            "Это ваша **приватная ветка** для работы с откатами от МП.\n\n"
                            "**Преимущества:**\n"
                            "✅ Все ваши откаты в одном месте\n"
                            "✅ Только вы и администраторы видят эту ветку\n"
                            "✅ Полная история общения сохраняется\n"
                            "✅ Защита от слива информации другим семьям\n\n"
                            "**Как создать откат?**\n"
                            "Нажмите кнопку ниже и выберите тип отката.",
                color=discord.Color.blue()
            )
            
            view = RollbackStartView(self)
            await thread.send(embed=embed, view=view)
            
            return thread
    
    async def create_report_embed(
        self,
        report: RollbackReport,
        author: discord.Member
    ) -> discord.Embed:
        """Создать embed для репорта"""
        type_label = REPORT_TYPES.get(report.report_type, "Неизвестно")
        status_emoji = STATUS_EMOJI.get(report.status, "❓")
        priority_emoji = PRIORITY_EMOJI.get(report.priority, "⚪")
        
        embed = discord.Embed(
            title=f"{type_label}",
            description=f"**Тема:** {report.subject}\n\n{report.description}",
            color=discord.Color.red() if report.priority == "urgent" else discord.Color.orange(),
            timestamp=report.created_at
        )
        
        embed.add_field(name="Статус", value=f"{status_emoji} {report.status}", inline=True)
        embed.add_field(name="Приоритет", value=f"{priority_emoji} {report.priority}", inline=True)
        embed.add_field(name="ID", value=f"`{report.id}`", inline=True)
        
        if report.reported_family:
            embed.add_field(name="Семья-нарушитель", value=report.reported_family, inline=True)
        
        if report.incident_location:
            embed.add_field(name="Место", value=report.incident_location, inline=True)
        
        if report.evidence_urls:
            evidence = json.loads(report.evidence_urls)
            embed.add_field(
                name="Доказательства",
                value=f"📸 Скриншотов: {report.screenshots_count}\n🎥 Видео: {report.videos_count}",
                inline=True
            )
        
        embed.set_footer(text=f"Автор: {author.name}", icon_url=author.avatar.url if author.avatar else None)
        
        return embed
    
    async def save_message(
        self,
        db,
        report_id: int,
        message: discord.Message,
        author: discord.Member,
        author_role: str
    ):
        """Сохранить сообщение в БД для анти-слива"""
        attachments_data = []
        if message.attachments:
            for att in message.attachments:
                attachments_data.append({
                    "filename": att.filename,
                    "url": att.url,
                    "size": att.size,
                    "content_type": att.content_type
                })
        
        new_message = RollbackMessage(
            report_id=report_id,
            message_id=message.id,
            author_id=author.id,
            author_role=author_role,
            content=message.content or "[Медиа]",
            attachments=json.dumps(attachments_data) if attachments_data else None,
        )
        db.add(new_message)
        await db.commit()
    
    async def log_action(
        self,
        db,
        guild_id: int,
        actor_id: int,
        actor_role: str,
        action_type: str,
        target_type: str,
        target_id: int,
        details: Optional[dict]
    ):
        """Логировать действие в аудит"""
        log_entry = RollbackAuditLog(
            guild_id=guild_id,
            actor_id=actor_id,
            actor_role=actor_role,
            action_type=action_type,
            target_type=target_type,
            target_id=target_id,
            details=json.dumps(details) if details else None,
        )
        db.add(log_entry)
        await db.commit()
    
    @app_commands.command(name="rollback", description="Создать откат от МП")
    async def rollback_command(self, interaction: discord.Interaction):
        """Главная команда для создания отката"""
        # Создаем или получаем приватную ветку
        thread = await self.get_or_create_thread(interaction.user, interaction.guild)
        
        if not thread:
            await interaction.response.send_message(
                "❌ Не удалось создать приватную ветку. Обратитесь к администрации.",
                ephemeral=True
            )
            return
        
        await interaction.response.send_message(
            f"✅ Ваша приватная ветка: {thread.mention}\n\n"
            "Используйте меню в ветке для создания отката.",
            ephemeral=True
        )
    
    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        """Логируем все сообщения в ветках откатов (анти-слив)"""
        if message.author.bot:
            return
        
        # Проверяем, это ветка отката?
        if not isinstance(message.channel, discord.Thread):
            return
        
        async with async_session() as db:
            stmt = select(RollbackThread).where(
                RollbackThread.thread_id == message.channel.id
            )
            result = await db.execute(stmt)
            thread = result.scalar_one_or_none()
            
            if not thread:
                return
            
            # Получаем последний активный репорт в этой ветке
            stmt = select(RollbackReport).where(
                and_(
                    RollbackReport.thread_id == thread.id,
                    RollbackReport.status.in_(["new", "in_progress"])
                )
            ).order_by(RollbackReport.created_at.desc())
            result = await db.execute(stmt)
            report = result.scalar_one_or_none()
            
            if report:
                # Сохраняем сообщение
                author_role = "admin" if message.author.guild_permissions.administrator else "user"
                await self.save_message(db, report.id, message, message.author, author_role)
                
                # Обновляем активность
                thread.last_activity_at = datetime.utcnow()
                await db.commit()


async def setup(bot: commands.Bot):
    await bot.add_cog(RollbackSystem(bot))
