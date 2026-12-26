from dataclasses import dataclass
import os
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Config:
    bot_token: str = os.getenv("BOT_TOKEN", "")
    owner_id: int = int(os.getenv("OWNER_ID", "1027555089"))
    second_owner_id: int = int(os.getenv("SECOND_OWNER_ID", "5046046819"))
    support_id: int = int(os.getenv("SUPPORT_ID", "1027555089"))
    support_username: str = os.getenv("SUPPORT_USERNAME", "")
    database_path: str = os.getenv("DATABASE_PATH", "data/bot.db")
    remnawave_url: str = os.getenv("REMNAWAVE_URL", "").rstrip("/")
    remnawave_token: str = os.getenv("REMNAWAVE_TOKEN", "")
    squad_uuid: str = os.getenv("REMNAWAVE_DEFAULT_SQUAD_UUID", "")
    yookassa_shop_id: str = os.getenv("YOOKASSA_SHOP_ID", "")
    yookassa_secret: str = os.getenv("YOOKASSA_SECRET_KEY", "")
    payment_return_url: str = os.getenv("PAYMENT_RETURN_URL", "https://t.me")
    poll_seconds: int = int(os.getenv("PAYMENT_POLL_SECONDS", "30"))


config = Config()
