from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import declarative_base, relationship


Base = declarative_base()


class Guild(Base):
    __tablename__ = "guilds"

    id = Column(BigInteger, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class User(Base):
    __tablename__ = "users"

    id = Column(BigInteger, primary_key=True, index=True)
    guild_id = Column(BigInteger, ForeignKey("guilds.id", ondelete="CASCADE"))
    name = Column(String(255), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    guild = relationship("Guild")


class VoiceSession(Base):
    __tablename__ = "voice_sessions"

    id = Column(Integer, primary_key=True, index=True)
    guild_id = Column(BigInteger, index=True, nullable=False)
    user_id = Column(BigInteger, index=True, nullable=False)
    channel_id = Column(BigInteger, nullable=False)
    started_at = Column(DateTime, default=datetime.utcnow)
    ended_at = Column(DateTime, nullable=True)
    duration_seconds = Column(Integer, default=0)
    is_afk = Column(Boolean, default=False)


class VoiceStats(Base):
    __tablename__ = "voice_stats"

    id = Column(Integer, primary_key=True, index=True)
    guild_id = Column(BigInteger, index=True, nullable=False)
    user_id = Column(BigInteger, index=True, nullable=False)
    total_seconds = Column(Integer, default=0)
    total_points = Column(Integer, default=0)


class RoleReward(Base):
    __tablename__ = "role_rewards"

    id = Column(Integer, primary_key=True, index=True)
    guild_id = Column(BigInteger, index=True, nullable=False)
    role_id = Column(BigInteger, nullable=False)
    threshold_points = Column(Integer, nullable=False)


class Ticket(Base):
    __tablename__ = "tickets"

    id = Column(Integer, primary_key=True, index=True)
    guild_id = Column(BigInteger, index=True, nullable=False)
    channel_id = Column(BigInteger, nullable=False)
    owner_id = Column(BigInteger, nullable=False)
    category = Column(String(64), nullable=False)
    status = Column(String(32), default="open")
    created_at = Column(DateTime, default=datetime.utcnow)
    closed_at = Column(DateTime, nullable=True)
    close_reason = Column(Text, nullable=True)


class TicketMessageArchive(Base):
    __tablename__ = "ticket_messages"

    id = Column(Integer, primary_key=True, index=True)
    ticket_id = Column(Integer, ForeignKey("tickets.id", ondelete="CASCADE"))
    author_id = Column(BigInteger, nullable=False)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class NotificationConfig(Base):
    __tablename__ = "notification_configs"

    id = Column(Integer, primary_key=True, index=True)
    guild_id = Column(BigInteger, index=True, nullable=False)
    type = Column(String(32), nullable=False)  # twitch, youtube, etc.
    target_channel_id = Column(BigInteger, nullable=False)
    ping_role_id = Column(BigInteger, nullable=True)
    payload = Column(Text, nullable=True)  # JSON string with extra config


class AdminActionLog(Base):
    __tablename__ = "admin_actions"

    id = Column(Integer, primary_key=True, index=True)
    guild_id = Column(BigInteger, index=True, nullable=False)
    user_id = Column(BigInteger, nullable=False)
    action = Column(String(64), nullable=False)
    # имя атрибута не может быть "metadata" в SQLAlchemy, поэтому используем другое
    details = Column("metadata", Text, nullable=True)  # JSON
    created_at = Column(DateTime, default=datetime.utcnow)


class FamilyApplication(Base):
    __tablename__ = "family_applications"

    id = Column(Integer, primary_key=True, index=True)
    guild_id = Column(BigInteger, index=True, nullable=False)
    user_id = Column(BigInteger, index=True, nullable=False)
    status = Column(String(32), default="pending")  # pending / approved / rejected
    created_at = Column(DateTime, default=datetime.utcnow)
    # JSON с ответами по шагам диалога
    answers = Column(Text, nullable=False)


class ChannelSettings(Base):
    __tablename__ = "channel_settings"

    id = Column(Integer, primary_key=True, index=True)
    guild_id = Column(BigInteger, index=True, nullable=False)
    setting_type = Column(String(50), nullable=False)  # 'creation_channel', 'approved_channel', 'rejected_channel'
    channel_id = Column(BigInteger, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class Gathering(Base):
    """Модель сбора/события"""
    __tablename__ = "gatherings"

    id = Column(Integer, primary_key=True, index=True)
    guild_id = Column(BigInteger, index=True, nullable=False)
    creator_id = Column(BigInteger, nullable=False)
    
    # Основные параметры
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    category = Column(String(64), nullable=True)  # raid, pvp, event, custom
    
    # Типы сборов и ограничения
    gathering_type = Column(String(32), default="standard")  # standard, timed, limited, role_required, recurring, private
    max_participants = Column(Integer, nullable=True)  # None = unlimited
    required_role_ids = Column(Text, nullable=True)  # JSON array of role IDs
    
    # Временные настройки
    start_time = Column(DateTime, nullable=True)
    auto_close_at = Column(DateTime, nullable=True)
    recurring_pattern = Column(Text, nullable=True)  # JSON: {type: 'weekly', day: 1, time: '20:00'}
    
    # Дополнительные опции
    auto_assign_role_id = Column(BigInteger, nullable=True)  # Роль, которая выдается участникам
    notification_enabled = Column(Boolean, default=True)
    is_private = Column(Boolean, default=False)
    
    # Статус и метаданные
    status = Column(String(32), default="active")  # active, full, closed, archived
    message_id = Column(BigInteger, nullable=True)  # ID сообщения с панелью
    channel_id = Column(BigInteger, nullable=True)  # Канал с панелью
    
    # Аудит
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    closed_at = Column(DateTime, nullable=True)
    
    # Связи
    participants = relationship("GatheringParticipant", back_populates="gathering", cascade="all, delete-orphan")


class GatheringParticipant(Base):
    """Участники сбора"""
    __tablename__ = "gathering_participants"

    id = Column(Integer, primary_key=True, index=True)
    gathering_id = Column(Integer, ForeignKey("gatherings.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(BigInteger, index=True, nullable=False)
    
    # Статус участника
    status = Column(String(32), default="joined")  # joined, reserve, left
    
    # Метаданные
    joined_at = Column(DateTime, default=datetime.utcnow)
    left_at = Column(DateTime, nullable=True)
    notes = Column(Text, nullable=True)  # Дополнительные заметки
    
    # Связи
    gathering = relationship("Gathering", back_populates="participants")


class GatheringTemplate(Base):
    """Шаблоны для повторяющихся сборов"""
    __tablename__ = "gathering_templates"

    id = Column(Integer, primary_key=True, index=True)
    guild_id = Column(BigInteger, index=True, nullable=False)
    creator_id = Column(BigInteger, nullable=False)
    
    # Название шаблона
    template_name = Column(String(255), nullable=False)
    
    # Параметры шаблона (копируются при создании сбора)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    category = Column(String(64), nullable=True)
    gathering_type = Column(String(32), default="standard")
    max_participants = Column(Integer, nullable=True)
    required_role_ids = Column(Text, nullable=True)
    auto_assign_role_id = Column(BigInteger, nullable=True)
    notification_enabled = Column(Boolean, default=True)
    is_private = Column(Boolean, default=False)
    
    # Метаданные
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    usage_count = Column(Integer, default=0)  # Счетчик использований


class RollbackThread(Base):
    """Приватная ветка для работы с откатами пользователя"""
    __tablename__ = "rollback_threads"

    id = Column(Integer, primary_key=True, index=True)
    guild_id = Column(BigInteger, index=True, nullable=False)
    user_id = Column(BigInteger, index=True, nullable=False)
    
    # Discord thread/channel
    thread_id = Column(BigInteger, unique=True, nullable=False)  # ID приватной ветки
    parent_channel_id = Column(BigInteger, nullable=False)  # Родительский канал
    
    # Статус
    is_active = Column(Boolean, default=True)
    is_archived = Column(Boolean, default=False)
    
    # Метаданные
    created_at = Column(DateTime, default=datetime.utcnow)
    last_activity_at = Column(DateTime, default=datetime.utcnow)
    archived_at = Column(DateTime, nullable=True)
    
    # Связи
    reports = relationship("RollbackReport", back_populates="thread", cascade="all, delete-orphan")


class RollbackReport(Base):
    """Отчет/репорт об откате от МП"""
    __tablename__ = "rollback_reports"

    id = Column(Integer, primary_key=True, index=True)
    thread_id = Column(Integer, ForeignKey("rollback_threads.id", ondelete="CASCADE"), nullable=False)
    guild_id = Column(BigInteger, index=True, nullable=False)
    user_id = Column(BigInteger, index=True, nullable=False)
    
    # Информация об откате
    report_type = Column(String(64), nullable=False)  # mp_rollback, punishment, unfair_action, other
    subject = Column(String(255), nullable=False)  # Тема отката
    description = Column(Text, nullable=False)  # Подробное описание
    
    # Доказательства
    evidence_urls = Column(Text, nullable=True)  # JSON array с ссылками на доказательства
    screenshots_count = Column(Integer, default=0)
    videos_count = Column(Integer, default=0)
    
    # Данные о нарушителе/ситуации
    reported_user_id = Column(BigInteger, nullable=True)  # ID нарушителя если есть
    reported_family = Column(String(255), nullable=True)  # Название семьи-нарушителя
    incident_date = Column(DateTime, nullable=True)  # Когда произошел инцидент
    incident_location = Column(String(255), nullable=True)  # Где произошло
    
    # Статус обработки
    status = Column(String(32), default="new")  # new, in_progress, resolved, rejected, closed
    priority = Column(String(32), default="normal")  # low, normal, high, urgent
    
    # Ответственный администратор
    assigned_admin_id = Column(BigInteger, nullable=True)
    
    # Решение
    resolution = Column(Text, nullable=True)  # Текст решения
    resolution_date = Column(DateTime, nullable=True)
    
    # Метаданные
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    closed_at = Column(DateTime, nullable=True)
    
    # Связи
    thread = relationship("RollbackThread", back_populates="reports")
    messages = relationship("RollbackMessage", back_populates="report", cascade="all, delete-orphan")


class RollbackMessage(Base):
    """Сообщения в ветке отката (для анти-слива и истории)"""
    __tablename__ = "rollback_messages"

    id = Column(Integer, primary_key=True, index=True)
    report_id = Column(Integer, ForeignKey("rollback_reports.id", ondelete="CASCADE"), nullable=False)
    
    # Discord данные
    message_id = Column(BigInteger, unique=True, nullable=False)
    author_id = Column(BigInteger, index=True, nullable=False)
    author_role = Column(String(32), nullable=False)  # user, admin, system
    
    # Содержимое
    content = Column(Text, nullable=False)
    attachments = Column(Text, nullable=True)  # JSON array с информацией о вложениях
    
    # Метаданные
    is_deleted = Column(Boolean, default=False)
    is_edited = Column(Boolean, default=False)
    original_content = Column(Text, nullable=True)  # Оригинальное содержимое если редактировалось
    
    created_at = Column(DateTime, default=datetime.utcnow)
    edited_at = Column(DateTime, nullable=True)
    deleted_at = Column(DateTime, nullable=True)
    
    # Связи
    report = relationship("RollbackReport", back_populates="messages")


class RollbackAuditLog(Base):
    """Аудит всех действий в системе откатов (анти-слив)"""
    __tablename__ = "rollback_audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    guild_id = Column(BigInteger, index=True, nullable=False)
    
    # Действующее лицо
    actor_id = Column(BigInteger, index=True, nullable=False)
    actor_role = Column(String(32), nullable=False)  # user, admin, moderator, system
    
    # Действие
    action_type = Column(String(64), nullable=False)  # create_report, update_status, delete_message, etc.
    target_type = Column(String(64), nullable=False)  # report, message, thread
    target_id = Column(BigInteger, nullable=False)
    
    # Детали
    details = Column(Text, nullable=True)  # JSON с дополнительной информацией
    
    # IP и метаданные (для анти-слива)
    ip_address = Column(String(45), nullable=True)  # IPv4 или IPv6
    user_agent = Column(String(255), nullable=True)
    
    # Временная метка
    created_at = Column(DateTime, default=datetime.utcnow)


class StatsSession(Base):
    """Сессия загрузки статистики (один скриншот)"""
    __tablename__ = "stats_sessions"

    id = Column(Integer, primary_key=True, index=True)
    guild_id = Column(BigInteger, index=True, nullable=False)
    uploaded_by = Column(BigInteger, nullable=False)  # ID пользователя, загрузившего статистику
    
    # Информация о сессии
    session_name = Column(String(255), nullable=False)  # Название сессии (например, "Станция RON - 08.02.2024")
    session_date = Column(DateTime, nullable=False)  # Дата/время сессии
    image_url = Column(String(500), nullable=False)  # URL скриншота
    notes = Column(Text, nullable=True)  # Дополнительные заметки
    
    # Статистика сессии
    total_players = Column(Integer, default=0)  # Количество игроков в сессии
    
    # Метаданные
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Связи
    player_stats = relationship("PlayerStatsHistory", back_populates="session", cascade="all, delete-orphan")


class PlayerStats(Base):
    """Общая статистика игрока (аккумулированная)"""
    __tablename__ = "player_stats"

    id = Column(Integer, primary_key=True, index=True)
    guild_id = Column(BigInteger, index=True, nullable=False)
    player_name = Column(String(255), index=True, nullable=False)  # Имя игрока
    
    # Общая статистика
    total_kills = Column(Integer, default=0)  # Всего убийств
    total_damage = Column(Integer, default=0)  # Всего урона
    sessions_played = Column(Integer, default=0)  # Сколько сессий сыграно
    
    # Метаданные
    first_seen = Column(DateTime, default=datetime.utcnow)  # Первое появление
    last_seen = Column(DateTime, nullable=True)  # Последняя активность
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Связи
    history = relationship("PlayerStatsHistory", back_populates="player", cascade="all, delete-orphan")


class PlayerStatsHistory(Base):
    """История статистики игрока по сессиям"""
    __tablename__ = "player_stats_history"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("stats_sessions.id", ondelete="CASCADE"), nullable=False)
    player_id = Column(Integer, ForeignKey("player_stats.id", ondelete="CASCADE"), nullable=False)
    
    # Данные из скриншота
    player_name = Column(String(255), nullable=False)
    team = Column(String(100), nullable=True)  # Название команды (MCQUEEN, Rockefeller)
    kills = Column(Integer, default=0)  # Убийства в этой сессии
    accuracy = Column(Integer, default=0)  # Процент попаданий
    headshot_rate = Column(Integer, default=0)  # Процент в голову
    damage = Column(Integer, default=0)  # Урон в этой сессии
    
    # Метаданные
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Связи
    session = relationship("StatsSession", back_populates="player_stats")
    player = relationship("PlayerStats", back_populates="history")

