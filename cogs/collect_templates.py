"""
Система шаблонов для сборов
"""
import json
from datetime import datetime
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands
from sqlalchemy import select, and_

from database.session import async_session
from database.models import Gathering, GatheringTemplate


class TemplateCreateModal(discord.ui.Modal, title="Создание шаблона"):
    """Модальное окно для создания шаблона"""
    
    template_name_input = discord.ui.TextInput(
        label="Название шаблона",
        placeholder="Например: Еженедельный рейд",
        required=True,
        max_length=255,
    )
    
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
    
    def __init__(self, cog: "GatheringTemplates"):
        super().__init__()
        self.cog = cog
    
    async def on_submit(self, interaction: discord.Interaction):
        # Парсим максимум участников
        max_participants = None
        if self.max_participants_input.value:
            try:
                max_participants = int(self.max_participants_input.value)
                if max_participants < 1:
                    max_participants = None
            except ValueError:
                max_participants = None
        
        # Создаем шаблон в БД
        async with async_session() as db:
            new_template = GatheringTemplate(
                guild_id=interaction.guild_id,
                creator_id=interaction.user.id,
                template_name=self.template_name_input.value,
                title=self.title_input.value,
                description=self.description_input.value or None,
                max_participants=max_participants,
                category="custom",
                gathering_type="standard",
                notification_enabled=True,
                is_private=False,
            )
            
            db.add(new_template)
            await db.commit()
            await db.refresh(new_template)
            
            await interaction.response.send_message(
                f"✅ Шаблон **{new_template.template_name}** создан!\n"
                f"ID шаблона: `{new_template.id}`\n\n"
                f"Используйте `/gather_template use {new_template.id}` чтобы создать сбор из этого шаблона.",
                ephemeral=True
            )


class GatheringTemplates(commands.GroupCog, name="gather_template"):
    """Команды для работы с шаблонами сборов"""
    
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        super().__init__()
    
    @app_commands.command(name="create", description="Создать новый шаблон сбора")
    async def create_template(self, interaction: discord.Interaction):
        """Создать шаблон для быстрого создания сборов"""
        modal = TemplateCreateModal(self)
        await interaction.response.send_modal(modal)
    
    @app_commands.command(name="list", description="Показать все шаблоны сервера")
    async def list_templates(self, interaction: discord.Interaction):
        """Показать список доступных шаблонов"""
        async with async_session() as db:
            stmt = select(GatheringTemplate).where(
                GatheringTemplate.guild_id == interaction.guild_id
            ).order_by(GatheringTemplate.usage_count.desc())
            
            result = await db.execute(stmt)
            templates = result.scalars().all()
            
            if not templates:
                await interaction.response.send_message(
                    "📭 На сервере нет сохраненных шаблонов.\n\n"
                    "Используйте `/gather_template create` чтобы создать первый шаблон!",
                    ephemeral=True
                )
                return
            
            embed = discord.Embed(
                title="📋 Шаблоны сборов",
                description="Используйте `/gather_template use <id>` для создания сбора из шаблона",
                color=discord.Color.blue()
            )
            
            for template in templates[:15]:
                embed.add_field(
                    name=f"{template.template_name} (ID: {template.id})",
                    value=f"**Название:** {template.title}\n"
                          f"**Категория:** {template.category}\n"
                          f"**Использований:** {template.usage_count}",
                    inline=False
                )
            
            if len(templates) > 15:
                embed.set_footer(text=f"Показано 15 из {len(templates)} шаблонов")
            
            await interaction.response.send_message(embed=embed, ephemeral=True)
    
    @app_commands.command(name="use", description="Создать сбор из шаблона")
    @app_commands.describe(template_id="ID шаблона")
    async def use_template(self, interaction: discord.Interaction, template_id: int):
        """Создать новый сбор на основе шаблона"""
        async with async_session() as db:
            # Получаем шаблон
            stmt = select(GatheringTemplate).where(
                and_(
                    GatheringTemplate.id == template_id,
                    GatheringTemplate.guild_id == interaction.guild_id
                )
            )
            result = await db.execute(stmt)
            template = result.scalar_one_or_none()
            
            if not template:
                await interaction.response.send_message(
                    "❌ Шаблон не найден!",
                    ephemeral=True
                )
                return
            
            # Создаем сбор из шаблона
            new_gathering = Gathering(
                guild_id=interaction.guild_id,
                creator_id=interaction.user.id,
                title=template.title,
                description=template.description,
                category=template.category,
                gathering_type=template.gathering_type,
                max_participants=template.max_participants,
                notification_enabled=template.notification_enabled,
                is_private=template.is_private,
                status="active",
            )
            
            # Копируем роли если есть
            if template.required_role_ids:
                new_gathering.required_role_ids = template.required_role_ids
            
            if template.auto_assign_role_id:
                new_gathering.auto_assign_role_id = template.auto_assign_role_id
            
            db.add(new_gathering)
            
            # Увеличиваем счетчик использований
            template.usage_count += 1
            
            await db.commit()
            await db.refresh(new_gathering)
            
            # Отправляем панель сбора
            channel = interaction.channel
            collect_cog = self.bot.get_cog("CollectSystem")
            
            if collect_cog:
                embed, view = await collect_cog.create_gathering_embed(new_gathering, db)
                message = await channel.send(embed=embed, view=view)
                
                # Сохраняем ID сообщения
                new_gathering.message_id = message.id
                new_gathering.channel_id = channel.id
                await db.commit()
            
            await interaction.response.send_message(
                f"✅ Сбор **{new_gathering.title}** создан из шаблона **{template.template_name}**!",
                ephemeral=True
            )
    
    @app_commands.command(name="delete", description="Удалить шаблон")
    @app_commands.describe(template_id="ID шаблона")
    @app_commands.default_permissions(administrator=True)
    async def delete_template(self, interaction: discord.Interaction, template_id: int):
        """Удалить шаблон"""
        async with async_session() as db:
            stmt = select(GatheringTemplate).where(
                and_(
                    GatheringTemplate.id == template_id,
                    GatheringTemplate.guild_id == interaction.guild_id
                )
            )
            result = await db.execute(stmt)
            template = result.scalar_one_or_none()
            
            if not template:
                await interaction.response.send_message(
                    "❌ Шаблон не найден!",
                    ephemeral=True
                )
                return
            
            template_name = template.template_name
            await db.delete(template)
            await db.commit()
            
            await interaction.response.send_message(
                f"✅ Шаблон **{template_name}** удален!",
                ephemeral=True
            )
    
    @app_commands.command(name="edit", description="Редактировать шаблон")
    @app_commands.describe(
        template_id="ID шаблона",
        template_name="Новое название шаблона",
        title="Новое название сбора",
        description="Новое описание"
    )
    @app_commands.default_permissions(administrator=True)
    async def edit_template(
        self,
        interaction: discord.Interaction,
        template_id: int,
        template_name: Optional[str] = None,
        title: Optional[str] = None,
        description: Optional[str] = None
    ):
        """Редактировать существующий шаблон"""
        async with async_session() as db:
            stmt = select(GatheringTemplate).where(
                and_(
                    GatheringTemplate.id == template_id,
                    GatheringTemplate.guild_id == interaction.guild_id
                )
            )
            result = await db.execute(stmt)
            template = result.scalar_one_or_none()
            
            if not template:
                await interaction.response.send_message(
                    "❌ Шаблон не найден!",
                    ephemeral=True
                )
                return
            
            changes = []
            
            if template_name:
                template.template_name = template_name
                changes.append(f"Название шаблона: **{template_name}**")
            
            if title:
                template.title = title
                changes.append(f"Название сбора: **{title}**")
            
            if description:
                template.description = description
                changes.append("Описание обновлено")
            
            if not changes:
                await interaction.response.send_message(
                    "ℹ️ Не указано ни одного изменения!",
                    ephemeral=True
                )
                return
            
            template.updated_at = datetime.utcnow()
            await db.commit()
            
            changes_text = "\n".join(changes)
            await interaction.response.send_message(
                f"✅ Шаблон обновлен!\n\n{changes_text}",
                ephemeral=True
            )
    
    @app_commands.command(name="info", description="Информация о шаблоне")
    @app_commands.describe(template_id="ID шаблона")
    async def template_info(self, interaction: discord.Interaction, template_id: int):
        """Показать детальную информацию о шаблоне"""
        async with async_session() as db:
            stmt = select(GatheringTemplate).where(
                and_(
                    GatheringTemplate.id == template_id,
                    GatheringTemplate.guild_id == interaction.guild_id
                )
            )
            result = await db.execute(stmt)
            template = result.scalar_one_or_none()
            
            if not template:
                await interaction.response.send_message(
                    "❌ Шаблон не найден!",
                    ephemeral=True
                )
                return
            
            from cogs.collect_system import CATEGORIES, GATHERING_TYPES
            
            category_label = dict(CATEGORIES).get(template.category, template.category)
            type_label = GATHERING_TYPES.get(template.gathering_type, template.gathering_type)
            
            embed = discord.Embed(
                title=f"📋 {template.template_name}",
                description=f"ID: `{template.id}`",
                color=discord.Color.blue(),
                timestamp=template.created_at
            )
            
            embed.add_field(
                name="Параметры сбора",
                value=f"**Название:** {template.title}\n"
                      f"**Категория:** {category_label}\n"
                      f"**Тип:** {type_label}",
                inline=False
            )
            
            if template.description:
                embed.add_field(
                    name="Описание",
                    value=template.description[:1024],
                    inline=False
                )
            
            embed.add_field(
                name="Настройки",
                value=f"**Макс. участников:** {template.max_participants or 'без лимита'}\n"
                      f"**Уведомления:** {'✅' if template.notification_enabled else '❌'}\n"
                      f"**Приватный:** {'✅' if template.is_private else '❌'}",
                inline=False
            )
            
            embed.add_field(
                name="Статистика",
                value=f"**Использований:** {template.usage_count}\n"
                      f"**Создан:** <t:{int(template.created_at.timestamp())}:R>",
                inline=False
            )
            
            try:
                creator = await self.bot.fetch_user(template.creator_id)
                embed.set_footer(
                    text=f"Создатель: {creator.name}",
                    icon_url=creator.avatar.url if creator.avatar else None
                )
            except:
                embed.set_footer(text=f"Создатель ID: {template.creator_id}")
            
            await interaction.response.send_message(embed=embed, ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(GatheringTemplates(bot))
