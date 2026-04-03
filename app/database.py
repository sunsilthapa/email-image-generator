import sqlite3
from contextlib import contextmanager
from app.config import DB_PATH


def get_connection():
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def get_db():
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    with get_db() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS clients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS brand_kits (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id INTEGER NOT NULL UNIQUE REFERENCES clients(id) ON DELETE CASCADE,
                brand_name TEXT DEFAULT '',
                brand_description TEXT DEFAULT '',
                logo_path TEXT DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS brand_assets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
                name TEXT DEFAULT '',
                image_path TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS reference_templates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
                name TEXT DEFAULT '',
                image_path TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS generations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
                reference_template_id INTEGER REFERENCES reference_templates(id) ON DELETE SET NULL,
                product_asset_id INTEGER REFERENCES brand_assets(id) ON DELETE SET NULL,
                prompt TEXT NOT NULL,
                num_variations INTEGER DEFAULT 1,
                status TEXT DEFAULT 'pending',
                error_message TEXT DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS generated_images (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                generation_id INTEGER NOT NULL REFERENCES generations(id) ON DELETE CASCADE,
                variation_number INTEGER NOT NULL,
                image_path TEXT NOT NULL,
                prompt_json TEXT DEFAULT '',
                creative_direction TEXT DEFAULT '',
                is_favorite INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)

        # Migrations: add columns if missing
        for col, default in [("prompt_json", "''"), ("creative_direction", "''")]:
            try:
                conn.execute(f"ALTER TABLE generated_images ADD COLUMN {col} TEXT DEFAULT {default}")
            except Exception:
                pass  # column already exists

        # Migration: add reference_template_ids (JSON array) + total_images to generations
        for col, default in [("reference_template_ids", "'[]'"), ("total_images", "0")]:
            try:
                conn.execute(f"ALTER TABLE generations ADD COLUMN {col} TEXT DEFAULT {default}" if col == "reference_template_ids"
                             else f"ALTER TABLE generations ADD COLUMN {col} INTEGER DEFAULT {default}")
            except Exception:
                pass

        # Migration: add reference_name to generated_images for grouping
        try:
            conn.execute("ALTER TABLE generated_images ADD COLUMN reference_name TEXT DEFAULT ''")
        except Exception:
            pass
