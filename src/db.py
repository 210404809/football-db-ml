"""Veritabanı bağlantısı. Ayarlar ortam değişkeninden okunur."""
import os
from sqlalchemy import create_engine

DB_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg2://football:football123@localhost:5434/football",
)


def get_engine():
    return create_engine(DB_URL)
