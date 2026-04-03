import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env", override=True)

DATA_DIR = BASE_DIR / "data"
UPLOADS_DIR = DATA_DIR / "uploads"
GENERATED_DIR = DATA_DIR / "generated"
DB_PATH = DATA_DIR / "email_images.db"

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
GOOGLE_API_KEY = os.environ.get("GOOGLE_API_KEY", "")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash-image")
FAL_KEY = os.environ.get("FAL_KEY", "")
FAL_MODEL = os.environ.get("FAL_MODEL", "nano-banana-2")  # "nano-banana-2" or "nano-banana-pro"

for d in [DATA_DIR, UPLOADS_DIR, GENERATED_DIR]:
    d.mkdir(parents=True, exist_ok=True)
