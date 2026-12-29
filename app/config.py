"""Settings loaded from .env."""

import os

from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.environ["DATABASE_URL"]
OPENAI_MODEL = os.environ["OPENAI_MODEL"]
TIMEZONE = "Europe/Warsaw"