"""Settings, read from environment variables (or a .env file)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

LANGUAGES = {
    "sv": "Swedish",
    "fr": "French",
    "ar": "Arabic",
    "ru": "Russian",
}
DEFAULT_LANG = "sv"

# Colours the vision model knows how to name reliably.
COLOURS = ["yellow", "green", "pink", "blue", "orange", "purple", "red"]
DEFAULT_TARGET_COLOUR = "yellow"
DEFAULT_ENGLISH_COLOUR = "green"


def _ids(raw: str) -> set[int]:
    return {int(x) for x in raw.replace(" ", "").split(",") if x}


@dataclass
class Settings:
    telegram_token: str = field(default_factory=lambda: os.getenv("TELEGRAM_BOT_TOKEN", ""))
    gemini_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    gemini_model: str = field(default_factory=lambda: os.getenv("GEMINI_MODEL", "auto"))
    mock_vision: bool = field(default_factory=lambda: os.getenv("MOCK_VISION", "0") == "1")
    allowed_user_ids: set[int] = field(default_factory=lambda: _ids(os.getenv("ALLOWED_USER_IDS", "")))
    db_path: Path = field(default_factory=lambda: Path(os.getenv("DB_PATH", "data/cards.db")))
    export_dir: Path = field(default_factory=lambda: Path(os.getenv("EXPORT_DIR", "data/exports")))

    def check(self) -> list[str]:
        problems = []
        if not self.telegram_token:
            problems.append("TELEGRAM_BOT_TOKEN is missing (get it from @BotFather).")
        if not self.mock_vision and not self.gemini_key:
            problems.append("GEMINI_API_KEY is missing (or set MOCK_VISION=1 to test without it).")
        return problems
