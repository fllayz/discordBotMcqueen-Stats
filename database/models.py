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

