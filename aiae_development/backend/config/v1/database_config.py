from pydantic import Field, SecretStr
from sqlalchemy.engine import URL

from config.v1 import BaseSettingsWrapper


class DatabaseConfig(BaseSettingsWrapper):
    """PostgreSQL connection settings loaded from the backend .env file."""

    POSTGRES_DB_NAME: str = "AIAE"
    POSTGRES_HOST: str = "127.0.0.1"
    POSTGRES_PORT: int = Field(default=5432, ge=1, le=65535)
    POSTGRES_USER: str = "postgres"
    POSTGRES_PASSWORD: SecretStr
    POSTGRES_POOL_SIZE: int = Field(default=5, ge=1)
    POSTGRES_MAX_OVERFLOW: int = Field(default=10, ge=0)
    POSTGRES_POOL_TIMEOUT_SECONDS: float = Field(default=30, gt=0)
    POSTGRES_POOL_RECYCLE_SECONDS: int = Field(default=1800, gt=0)
    POSTGRES_CONNECT_TIMEOUT_SECONDS: float = Field(default=10, gt=0)
    POSTGRES_COMMAND_TIMEOUT_SECONDS: float = Field(default=30, gt=0)
    POSTGRES_APPLICATION_NAME: str = Field(
        default="aiae-backend", min_length=1, max_length=63
    )

    def get_database_url(self) -> URL:
        """Build the SQLAlchemy URL without storing a plain-text DSN."""
        return URL.create(
            drivername="postgresql+asyncpg",
            username=self.POSTGRES_USER,
            password=self.POSTGRES_PASSWORD.get_secret_value(),
            host=self.POSTGRES_HOST,
            port=self.POSTGRES_PORT,
            database=self.POSTGRES_DB_NAME,
        )

    def get_psycopg_connection_string(self) -> str:
        """Build the psycopg URL used by the LangGraph checkpoint saver."""

        return URL.create(
            drivername="postgresql",
            username=self.POSTGRES_USER,
            password=self.POSTGRES_PASSWORD.get_secret_value(),
            host=self.POSTGRES_HOST,
            port=self.POSTGRES_PORT,
            database=self.POSTGRES_DB_NAME,
        ).render_as_string(hide_password=False)


db_config = DatabaseConfig()
