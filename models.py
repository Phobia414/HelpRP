from sqlalchemy import (
    BigInteger, Boolean, Column, DateTime, ForeignKey, Integer,
    String, Text, UniqueConstraint, func
)
from sqlalchemy.orm import relationship
from database import Base


class MotherConfig(Base):
    """Глобальные настройки материнского бота (реклама, цена)."""
    __tablename__ = "mother_config"

    id = Column(Integer, primary_key=True, default=1)
    ad_text = Column(Text, default="📢 Создай своего ролевого бота за 5 минут — @your_platform_bot")
    ad_button_text = Column(String(64), default="Перейти в канал")
    ad_button_url = Column(String(512), default="https://t.me/your_channel")
    ad_price_stars = Column(Integer, default=100)
    ad_show_on_start = Column(Boolean, default=True)
    ad_show_after_survey = Column(Boolean, default=True)
    ad_show_on_accept = Column(Boolean, default=True)
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())


class ChildBot(Base):
    """Каждый подключённый дочерний бот."""
    __tablename__ = "child_bots"

    id = Column(Integer, primary_key=True)
    token = Column(String(128), unique=True, nullable=False)
    bot_id = Column(BigInteger, unique=True, nullable=False)
    username = Column(String(64))
    title = Column(String(128))

    # Контент
    welcome_text = Column(Text, default="Добро пожаловать! Выбери роль и заполни анкету.")
    survey_mode = Column(String(16), default="questions")  # template | questions
    survey_template = Column(Text, nullable=True)
    link_mode = Column(String(16), default="manual")       # auto | manual | none
    link_url = Column(String(512), nullable=True)

    # Реклама
    ad_disabled = Column(Boolean, default=False)

    # Статус
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=func.now())

    roles = relationship("Role", back_populates="bot", cascade="all, delete-orphan")
    questions = relationship("SurveyQuestion", back_populates="bot", cascade="all, delete-orphan")
    admins = relationship("BotAdmin", back_populates="bot", cascade="all, delete-orphan")
    applications = relationship("Application", back_populates="bot", cascade="all, delete-orphan")


class BotAdmin(Base):
    """Админы дочернего бота. Главный админ — тот, кто подключил бота."""
    __tablename__ = "bot_admins"
    __table_args__ = (UniqueConstraint("bot_id", "user_id", name="uq_bot_admin"),)

    id = Column(Integer, primary_key=True)
    bot_id = Column(Integer, ForeignKey("child_bots.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(BigInteger, nullable=False)
    is_main = Column(Boolean, default=False)

    # Права (для обычных админов)
    can_accept = Column(Boolean, default=True)
    can_decline = Column(Boolean, default=True)
    can_message_players = Column(Boolean, default=True)
    can_send_link = Column(Boolean, default=False)
    can_edit_roles = Column(Boolean, default=False)
    can_edit_survey = Column(Boolean, default=False)
    can_edit_welcome = Column(Boolean, default=False)
    can_edit_link_mode = Column(Boolean, default=False)
    can_manage_admins = Column(Boolean, default=False)
    can_edit_bot_settings = Column(Boolean, default=False)

    bot = relationship("ChildBot", back_populates="admins")


class Role(Base):
    """Роль внутри конкретного дочернего бота."""
    __tablename__ = "roles"

    id = Column(Integer, primary_key=True)
    bot_id = Column(Integer, ForeignKey("child_bots.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(128), nullable=False)
    role_type = Column(String(16), default="canon")  # canon | npc
    is_hidden = Column(Boolean, default=False)
    is_taken = Column(Boolean, default=False)

    bot = relationship("ChildBot", back_populates="roles")


class SurveyQuestion(Base):
    """Вопрос анкеты в режиме «вопросы»."""
    __tablename__ = "survey_questions"

    id = Column(Integer, primary_key=True)
    bot_id = Column(Integer, ForeignKey("child_bots.id", ondelete="CASCADE"), nullable=False)
    order = Column(Integer, default=0)
    text = Column(Text, nullable=False)
    answer_type = Column(String(16), default="text")  # text | buttons
    buttons_json = Column(Text, nullable=True)        # JSON-массив строк для кнопок

    bot = relationship("ChildBot", back_populates="questions")


class Application(Base):
    """Заявка игрока."""
    __tablename__ = "applications"

    id = Column(Integer, primary_key=True)
    bot_id = Column(Integer, ForeignKey("child_bots.id", ondelete="CASCADE"), nullable=False)
    player_id = Column(BigInteger, nullable=False)
    player_username = Column(String(64), nullable=True)
    role_id = Column(Integer, ForeignKey("roles.id", ondelete="SET NULL"), nullable=True)
    role_name = Column(String(128))

    status = Column(String(16), default="pending")  # pending | accepted | declined | link_sent
    survey_data = Column(Text, nullable=True)        # JSON: ответы или текст шаблона
    decline_reason = Column(String(256), nullable=True)
    created_at = Column(DateTime, default=func.now())

    bot = relationship("ChildBot", back_populates="applications")
    role = relationship("Role")


class Conversation(Base):
    """Переписка админ ↔ игрок через бота (вместо лички)."""
    __tablename__ = "conversations"

    id = Column(Integer, primary_key=True)
    application_id = Column(Integer, ForeignKey("applications.id", ondelete="CASCADE"), nullable=False)
    from_admin = Column(Boolean, default=False)  # True: админ → игрок, False: игрок → админ
    admin_user_id = Column(BigInteger, nullable=True)
    text = Column(Text, nullable=False)
    created_at = Column(DateTime, default=func.now())