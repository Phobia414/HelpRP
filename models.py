from sqlalchemy import BigInteger, Boolean, Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import relationship
from database import Base

class MotherConfig(Base):
    __tablename__ = "mother_config"
    id = Column(Integer, primary_key=True, default=1)
    ad_text = Column(Text, default="📢 Создай своего ролевого бота за 5 минут — @your_platform_bot")
    ad_price_stars = Column(Integer, default=100)
    auto_status_price_stars = Column(Integer, default=25)
    ad_show_start = Column(Boolean, default=True)
    ad_show_survey = Column(Boolean, default=True)
    ad_show_accept = Column(Boolean, default=True)

class ChildBot(Base):
    __tablename__ = "child_bots"
    id = Column(Integer, primary_key=True)
    token = Column(String(128), unique=True, nullable=False)
    bot_id = Column(BigInteger, unique=True, nullable=False)
    username = Column(String(64))
    title = Column(String(128))
    welcome_text = Column(Text, default="Добро пожаловать! Выбери роль и заполни анкету.")
    survey_mode = Column(String(16), default="questions")
    survey_template = Column(Text, nullable=True)
    link_mode = Column(String(16), default="manual")
    link_url = Column(String(512), nullable=True)
    ad_disabled = Column(Boolean, default=False)
    auto_status_enabled = Column(Boolean, default=False)
    can_buy_auto_status = Column(Boolean, default=True)
    show_direct_survey_btn = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=func.now())

    fandoms = relationship("ChildFandom", back_populates="bot", cascade="all, delete-orphan")
    regions = relationship("ChildRegion", back_populates="bot", cascade="all, delete-orphan")
    roles = relationship("Role", back_populates="bot", cascade="all, delete-orphan")
    questions = relationship("SurveyQuestion", back_populates="bot", cascade="all, delete-orphan")
    admins = relationship("BotAdmin", back_populates="bot", cascade="all, delete-orphan")
    applications = relationship("Application", back_populates="bot", cascade="all, delete-orphan")

class ChildFandom(Base):
    __tablename__ = "child_fandoms"
    id = Column(Integer, primary_key=True)
    bot_id = Column(Integer, ForeignKey("child_bots.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(64), nullable=False)
    bot = relationship("ChildBot", back_populates="fandoms")
    all_fandoms_text = Column(Text, nullable=True)

class ChildRegion(Base):
    __tablename__ = "child_regions"
    id = Column(Integer, primary_key=True)
    bot_id = Column(Integer, ForeignKey("child_bots.id", ondelete="CASCADE"), nullable=False)
    fandom_name = Column(String(64), default="Без фандома")
    name = Column(String(64), nullable=False)
    bot = relationship("ChildBot", back_populates="regions")

class BotAdmin(Base):
    __tablename__ = "bot_admins"
    __table_args__ = (UniqueConstraint("bot_id", "user_id", name="uq_bot_admin"),)
    id = Column(Integer, primary_key=True)
    bot_id = Column(Integer, ForeignKey("child_bots.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(BigInteger, nullable=False)
    is_main = Column(Boolean, default=False)
    can_accept = Column(Boolean, default=True)
    can_decline = Column(Boolean, default=True)
    can_message_players = Column(Boolean, default=True)
    can_edit_roles = Column(Boolean, default=True)
    can_edit_survey = Column(Boolean, default=True)
    can_edit_welcome = Column(Boolean, default=True)
    can_edit_link_mode = Column(Boolean, default=False)
    can_manage_admins = Column(Boolean, default=False)
    bot = relationship("ChildBot", back_populates="admins")

class Role(Base):
    __tablename__ = "roles"
    id = Column(Integer, primary_key=True)
    bot_id = Column(Integer, ForeignKey("child_bots.id", ondelete="CASCADE"), nullable=False)
    region = Column(String(64), default="Без раздела")
    name = Column(String(128), nullable=False)
    role_type = Column(String(16), default="canon")
    is_hidden = Column(Boolean, default=False)
    is_taken = Column(Boolean, default=False)
    bot = relationship("ChildBot", back_populates="roles")

class SurveyQuestion(Base):
    __tablename__ = "survey_questions"
    id = Column(Integer, primary_key=True)
    bot_id = Column(Integer, ForeignKey("child_bots.id", ondelete="CASCADE"), nullable=False)
    order = Column(Integer, default=0)
    text = Column(Text, nullable=False)
    answer_type = Column(String(16), default="text")
    buttons_json = Column(Text, nullable=True)
    bot = relationship("ChildBot", back_populates="questions")

class Application(Base):
    __tablename__ = "applications"
    id = Column(Integer, primary_key=True)
    bot_id = Column(Integer, ForeignKey("child_bots.id", ondelete="CASCADE"), nullable=False)
    player_id = Column(BigInteger, nullable=False)
    player_username = Column(String(64), nullable=True)
    role_id = Column(Integer, ForeignKey("roles.id", ondelete="SET NULL"), nullable=True)
    role_name = Column(String(128), nullable=True)
    status = Column(String(16), default="pending")
    survey_data = Column(Text, nullable=True)
    decline_reason = Column(String(256), nullable=True)
    created_at = Column(DateTime, default=func.now())
    bot = relationship("ChildBot", back_populates="applications")
    role = relationship("Role")

class CatalogProject(Base):
    __tablename__ = "catalog_projects"
    id = Column(Integer, primary_key=True)
    owner_id = Column(BigInteger, nullable=False)
    title = Column(String(128), nullable=False)
    project_type = Column(String(64), nullable=False)
    fandom = Column(String(64), nullable=False)
    description = Column(Text, nullable=False)
    link_url = Column(String(256), nullable=False)
    cover_file_id = Column(String(256), nullable=True)
    created_at = Column(DateTime, default=func.now())