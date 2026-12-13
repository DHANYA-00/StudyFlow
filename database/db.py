from sqlalchemy import (
    create_engine,
    Column,
    Integer,
    String,
    Text,
    DateTime,
    ForeignKey,
    UniqueConstraint,
    inspect
)

from sqlalchemy.orm import (
    declarative_base,
    sessionmaker,
    relationship
)

from datetime import datetime

from config.settings import DATABASE_URL


# DATABASE CONFIGURATION

connect_args = (
    {"check_same_thread": False}
    if DATABASE_URL.startswith("sqlite")
    else {}
)

engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    pool_pre_ping=True,
    pool_recycle=300
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)

Base = declarative_base()


# USER TABLE

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    subjects = relationship(
        "Subject",
        back_populates="user",
        cascade="all, delete-orphan"
    )


# AUTHENTICATION SESSIONS

class AuthSession(Base):
    __tablename__ = "auth_sessions"

    id = Column(Integer, primary_key=True, index=True)

    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    token_hash = Column(
        String(64),
        unique=True,
        nullable=False,
        index=True
    )

    expires_at = Column(
        DateTime,
        nullable=False
    )

    created_at = Column(
        DateTime,
        default=datetime.utcnow
    )


# SUBJECT TABLE

class Subject(Base):
    __tablename__ = "subjects"

    id = Column(Integer, primary_key=True, index=True)

    user_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False
    )

    name = Column(String(150), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="subjects")

    modules = relationship(
        "Module",
        back_populates="subject",
        cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "name",
            name="unique_subject_per_user"
        ),
    )


# MODULE TABLE

class Module(Base):
    __tablename__ = "modules"

    id = Column(Integer, primary_key=True, index=True)

    subject_id = Column(
        Integer,
        ForeignKey("subjects.id"),
        nullable=False
    )

    name = Column(String(150), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    subject = relationship("Subject", back_populates="modules")

    topics = relationship(
        "Topic",
        back_populates="module"
    )

    __table_args__ = (
        UniqueConstraint(
            "subject_id",
            "name",
            name="unique_module_per_subject"
        ),
    )


# LEARNING UNIT TABLE

class Topic(Base):
    __tablename__ = "topics"

    id = Column(Integer, primary_key=True, index=True)

    subject_id = Column(
        Integer,
        ForeignKey("subjects.id"),
        nullable=False
    )

    module_name = Column(String(150))

    module_id = Column(
        Integer,
        ForeignKey("modules.id"),
        nullable=True
    )

    title = Column(String(200), nullable=False)
    original_content = Column(Text, nullable=False)

    learning_status = Column(
        String(30),
        default="Not Completed",
        nullable=False
    )

    last_studied_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    subject = relationship("Subject")
    module = relationship("Module", back_populates="topics")

    notes = relationship(
        "StudyNote",
        back_populates="topic",
        cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint(
            "subject_id",
            "module_name",
            "title",
            name="unique_topic_per_module"
        ),
    )


# STUDY NOTES TABLE

class StudyNote(Base):
    __tablename__ = "study_notes"

    id = Column(Integer, primary_key=True, index=True)

    topic_id = Column(
        Integer,
        ForeignKey("topics.id"),
        nullable=False
    )

    content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    topic = relationship("Topic", back_populates="notes")


# DATABASE INITIALIZATION

def init_db():

    Base.metadata.create_all(bind=engine)

    # Update existing PostgreSQL tables
    if DATABASE_URL.startswith("postgresql"):

        inspector = inspect(engine)

        subject_columns = {
            column["name"]
            for column in inspector.get_columns("subjects")
        }

        with engine.begin() as connection:

            if "user_id" not in subject_columns:

                connection.exec_driver_sql("""
                    ALTER TABLE subjects
                    ADD COLUMN user_id INTEGER
                """)

                connection.exec_driver_sql("""
                    ALTER TABLE subjects
                    ADD CONSTRAINT fk_subjects_user
                    FOREIGN KEY (user_id) REFERENCES users(id)
                """)

                connection.exec_driver_sql("""
                    ALTER TABLE subjects
                    ALTER COLUMN user_id SET NOT NULL
                """)

            connection.exec_driver_sql("""
                ALTER TABLE subjects
                DROP CONSTRAINT IF EXISTS subjects_name_key
            """)

            connection.exec_driver_sql("""
                CREATE UNIQUE INDEX IF NOT EXISTS
                unique_subject_per_user
                ON subjects (user_id, name)
            """)

    # Existing topic migrations
    inspector = inspect(engine)

    columns = {
        column["name"]
        for column in inspector.get_columns("topics")
    }

    with engine.begin() as connection:

        if "learning_status" not in columns:
            connection.exec_driver_sql("""
                ALTER TABLE topics
                ADD COLUMN learning_status
                VARCHAR(30) NOT NULL DEFAULT 'Not Completed'
            """)

        if "module_id" not in columns:
            connection.exec_driver_sql("""
                ALTER TABLE topics
                ADD COLUMN module_id INTEGER
                REFERENCES modules(id)
            """)

    # Migrate topics without modules
    db = SessionLocal()

    try:

        topics = (
            db.query(Topic)
            .filter(Topic.module_id.is_(None))
            .all()
        )

        for topic in topics:

            module_name = topic.module_name or "Unassigned Module"

            module = (
                db.query(Module)
                .filter_by(
                    subject_id=topic.subject_id,
                    name=module_name
                )
                .first()
            )

            if not module:

                module = Module(
                    subject_id=topic.subject_id,
                    name=module_name
                )

                db.add(module)
                db.flush()

            topic.module = module

        db.commit()

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()

    print("StudyFlow database initialized successfully!")