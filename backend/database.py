import sqlite3
import os
import json
from datetime import datetime
from typing import List, Dict, Any, Optional

DB_PATH = os.getenv("DB_PATH", "data/automation.db")
EXPORT_DIR = "exports"

# Ensure data directory exists
os.makedirs("data", exist_ok=True)

def _migrate_episode_categories(cursor):
    """Add category columns to episodes table if missing (safe migration)."""
    existing = {row[1] for row in cursor.execute("PRAGMA table_info(episodes)").fetchall()}
    for col in ("category_primary", "category_secondary_1", "category_secondary_2"):
        if col not in existing:
            cursor.execute(f"ALTER TABLE episodes ADD COLUMN {col} TEXT")

def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Existing table for tracking processed files
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS processed_files (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            file_url TEXT UNIQUE,
            file_name TEXT,
            podcast_name TEXT,
            episode_title TEXT,
            status TEXT,
            created_at TIMESTAMP
        )
    ''')
<<<<<<< HEAD

    # Table for storing full analysis data
=======
    
    # NEW: Table for storing full analysis data (with categories)
>>>>>>> origin/main
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS episodes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT UNIQUE,
            podcast TEXT,
            episode TEXT,
            created_at TIMESTAMP,
            json_data TEXT,
            category_primary TEXT,
            category_secondary_1 TEXT,
            category_secondary_2 TEXT
        )
    ''')
<<<<<<< HEAD

    # Safe migration: add category columns if episodes table already existed without them
    _migrate_episode_categories(cursor)

    # Virtual table for FTS5 search
=======
    
    # Safe migration for existing tables (won't crash if they already exist)
    try:
        cursor.execute("ALTER TABLE episodes ADD COLUMN category_primary TEXT")
        cursor.execute("ALTER TABLE episodes ADD COLUMN category_secondary_1 TEXT")
        cursor.execute("ALTER TABLE episodes ADD COLUMN category_secondary_2 TEXT")
    except sqlite3.OperationalError:
        pass # Columns already exist
        
    # NEW: Virtual table for FTS5 search
    # Recreate table to ensure correct schema (standard FTS5, no external content)
>>>>>>> origin/main
    cursor.execute("DROP TABLE IF EXISTS episodes_fts")
    cursor.execute('''
        CREATE VIRTUAL TABLE episodes_fts USING fts5(
            title,
            summary,
            highlights,
            transcript,
            keywords
        )
    ''')

    # Users table for auth
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            hashed_password TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    # Categories table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            definition TEXT,
            keywords TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    conn.commit()
    conn.close()

def is_processed(file_url, filename=None):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    query = 'SELECT id FROM processed_files WHERE file_url = ?'
    args = [file_url]

    if filename:
        query += ' OR file_name = ?'
        args.append(filename)

        base_name = os.path.splitext(filename)[0]

        query += ' OR file_name = ?'
        args.append(base_name)

        query += ' OR file_name LIKE ?'
        args.append(f"{base_name}.%")

    cursor.execute(query, tuple(args))
    result = cursor.fetchone()
    conn.close()
    return result is not None

def mark_as_processed(file_url, file_name, podcast_name, episode_title, status="completed"):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    try:
        cursor.execute('''
            INSERT INTO processed_files (file_url, file_name, podcast_name, episode_title, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (file_url, file_name, podcast_name, episode_title, status, datetime.now()))
        conn.commit()
    except sqlite3.IntegrityError:
        pass
    finally:
        conn.close()

# --- Categories ---

def seed_categories(categories_list: List[Dict]):
    """Insert categories if they don't exist yet (idempotent)."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    for cat in categories_list:
        try:
            cursor.execute('''
                INSERT OR IGNORE INTO categories (slug, name, definition, keywords)
                VALUES (?, ?, ?, ?)
            ''', (cat["slug"], cat["name"], cat.get("definition", ""), cat.get("keywords", "")))
        except Exception as e:
            print(f"Error seeding category '{cat['slug']}': {e}")
    conn.commit()
    conn.close()

def get_categories() -> List[Dict]:
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT slug, name, definition, keywords FROM categories ORDER BY name")
    rows = cursor.fetchall()
    conn.close()
    return [{"slug": r[0], "name": r[1], "definition": r[2], "keywords": r[3]} for r in rows]

def update_episode_categories(filename: str, category_primary: str, category_secondary: List[str]) -> bool:
    """Update category columns and sync into json_data blob."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    sec_1 = category_secondary[0] if len(category_secondary) > 0 else None
    sec_2 = category_secondary[1] if len(category_secondary) > 1 else None
    try:
        cursor.execute('''
            UPDATE episodes
            SET category_primary = ?, category_secondary_1 = ?, category_secondary_2 = ?
            WHERE filename = ?
        ''', (category_primary, sec_1, sec_2, filename))

        if cursor.rowcount == 0:
            return False

        # Sync categories into json_data blob so detail view is consistent
        cursor.execute("SELECT json_data FROM episodes WHERE filename = ?", (filename,))
        row = cursor.fetchone()
        if row:
            data = json.loads(row[0])
            data["category_primary"] = category_primary
            data["category_secondary"] = [s for s in [sec_1, sec_2] if s]
            cursor.execute(
                "UPDATE episodes SET json_data = ? WHERE filename = ?",
                (json.dumps(data, ensure_ascii=False), filename)
            )

        conn.commit()
        return True
    except Exception as e:
        print(f"Error updating categories for {filename}: {e}")
        return False
    finally:
        conn.close()

# --- Episodes ---

def insert_episode(data: Dict[str, Any]):
    """Insert or update episode analysis in DB and update FTS index."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    filename = data.get("filename")
    podcast = data.get("podcast", "")
    episode_title = data.get("episode", "")
    json_str = json.dumps(data, ensure_ascii=False)

    # Extract categories — may live at top-level or inside analysis
    analysis = data.get("analysis", {}) or {}
    cat_primary = data.get("category_primary") or analysis.get("category_primary")
    cat_secondary_raw = data.get("category_secondary") or analysis.get("category_secondary", [])
    cat_sec_1 = cat_secondary_raw[0] if len(cat_secondary_raw) > 0 else None
    cat_sec_2 = cat_secondary_raw[1] if len(cat_secondary_raw) > 1 else None

    # Prepare text for FTS
    summary = analysis.get("summary", "")

    highlights_text = ""
    for h in analysis.get("highlights", []):
        highlights_text += f"{h.get('title', '')} {h.get('perex', '')} "

    transcript_text = ""
    if isinstance(data.get("transcript"), list):
        transcript_text = " ".join([t.get("text", "") for t in data["transcript"]])

    keywords_text = " ".join(analysis.get("keywords", []))
<<<<<<< HEAD

=======
    
    category_primary = analysis.get("category_primary")
    category_secondary = analysis.get("category_secondary", [])
    cat_sec_1 = category_secondary[0] if len(category_secondary) > 0 else None
    cat_sec_2 = category_secondary[1] if len(category_secondary) > 1 else None
    
>>>>>>> origin/main
    try:
        # Upsert — preserve existing categories if the new data has none
        cursor.execute('''
<<<<<<< HEAD
            INSERT INTO episodes
                (filename, podcast, episode, created_at, json_data,
                 category_primary, category_secondary_1, category_secondary_2)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(filename) DO UPDATE SET
                podcast = excluded.podcast,
                episode = excluded.episode,
                json_data = excluded.json_data,
                created_at = excluded.created_at,
                category_primary = COALESCE(excluded.category_primary, category_primary),
                category_secondary_1 = COALESCE(excluded.category_secondary_1, category_secondary_1),
                category_secondary_2 = COALESCE(excluded.category_secondary_2, category_secondary_2)
        ''', (filename, podcast, episode_title, datetime.now(), json_str,
              cat_primary, cat_sec_1, cat_sec_2))

=======
            INSERT INTO episodes (filename, podcast, episode, created_at, json_data, category_primary, category_secondary_1, category_secondary_2)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(filename) DO UPDATE SET
                podcast=excluded.podcast,
                episode=excluded.episode,
                json_data=excluded.json_data,
                created_at=excluded.created_at,
                category_primary=excluded.category_primary,
                category_secondary_1=excluded.category_secondary_1,
                category_secondary_2=excluded.category_secondary_2
        ''', (filename, podcast, episode_title, datetime.now(), json_str, category_primary, cat_sec_1, cat_sec_2))
        
>>>>>>> origin/main
        episode_id = cursor.lastrowid
        if not episode_id:
            cursor.execute("SELECT id FROM episodes WHERE filename = ?", (filename,))
            episode_id = cursor.fetchone()[0]

        # Update FTS index
        cursor.execute("DELETE FROM episodes_fts WHERE rowid = ?", (episode_id,))
        cursor.execute('''
            INSERT INTO episodes_fts (rowid, title, summary, highlights, transcript, keywords)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (episode_id, episode_title, summary, highlights_text, transcript_text, keywords_text))

        conn.commit()
        print(f"saved to DB: {filename}")

    except Exception as e:
        print(f"Error inserting episode to DB: {e}")
    finally:
        conn.close()

def update_episode_categories(filename: str, category_primary: str, category_secondary: List[str], full_json_data: dict):
    """Aktualizuje pouze kategorie a příslušný JSON dump u existující epizody v DB."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    cat_sec_1 = category_secondary[0] if len(category_secondary) > 0 else None
    cat_sec_2 = category_secondary[1] if len(category_secondary) > 1 else None
    json_str = json.dumps(full_json_data, ensure_ascii=False)
    
    try:
        cursor.execute('''
            UPDATE episodes 
            SET category_primary = ?, 
                category_secondary_1 = ?, 
                category_secondary_2 = ?,
                json_data = ?
            WHERE filename = ?
        ''', (category_primary, cat_sec_1, cat_sec_2, json_str, filename))
        conn.commit()
    except Exception as e:
        print(f"Error updating categories in DB: {e}")
    finally:
        conn.close()

def search_episodes(query: str) -> List[Dict[str, Any]]:
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    try:
        cursor.execute('''
<<<<<<< HEAD
            SELECT
                e.filename,
                e.podcast,
                e.episode,
                snippet(episodes_fts, 3, '<b>', '</b>', '...', 64) as preview,
                e.category_primary,
                e.category_secondary_1,
                e.category_secondary_2
=======
            SELECT 
                e.filename, 
                e.podcast, 
                e.episode,
                e.category_primary,
                e.category_secondary_1,
                e.category_secondary_2,
                snippet(episodes_fts, 3, '<b>', '</b>', '...', 64) as preview
>>>>>>> origin/main
            FROM episodes_fts f
            JOIN episodes e ON f.rowid = e.id
            WHERE episodes_fts MATCH ?
            ORDER BY rank
            LIMIT 50
        ''', (query,))

        results = []
        for row in cursor.fetchall():
            secondary = [s for s in [row[5], row[6]] if s]
            results.append({
                "filename": row[0],
                "podcast": row[1],
                "episode": row[2],
<<<<<<< HEAD
                "preview": row[3],
                "category_primary": row[4],
                "category_secondary": secondary,
=======
                "category_primary": row[3],
                "category_secondary_1": row[4],
                "category_secondary_2": row[5],
                "preview": row[6]
>>>>>>> origin/main
            })

        return results
    except Exception as e:
        print(f"Search error: {e}")
        return []
    finally:
        conn.close()

def get_all_episodes() -> List[Dict[str, Any]]:
    """Vrátí všechny epizody v databázi ke zpětné synchronizaci. Vrací plná JSON data."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    try:
        cursor.execute('SELECT json_data FROM episodes')
        results = []
        for row in cursor.fetchall():
            try:
                data = json.loads(row[0])
                results.append(data)
            except:
                pass
        return results
    except Exception as e:
        print(f"Error fetching all episodes: {e}")
        return []
    finally:
        conn.close()

def get_global_stats():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) FROM episodes")
    total = cursor.fetchone()[0]

    cursor.execute("SELECT json_data FROM episodes")

    from collections import Counter
    keyword_counter = Counter()

    for row in cursor.fetchall():
        try:
            data = json.loads(row[0])
            keywords = data.get("analysis", {}).get("keywords", [])
            for k in keywords:
                keyword_counter[k] += 1
        except:
            pass

    conn.close()

    top_keywords = [{"text": k, "count": v} for k, v in keyword_counter.most_common(20)]
    return {
        "total_episodes": total,
        "top_keywords": top_keywords
    }

def get_episode_detail(filename: str) -> Optional[Dict]:
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT json_data, category_primary, category_secondary_1, category_secondary_2 FROM episodes WHERE filename = ?",
        (filename,)
    )
    row = cursor.fetchone()
    conn.close()

    if row:
        data = json.loads(row[0])
        # Always reflect DB columns (may have been updated manually via PATCH)
        data["category_primary"] = row[1]
        data["category_secondary"] = [s for s in [row[2], row[3]] if s]
        return data
    return None

def get_uncategorized_episodes() -> List[Dict]:
    """Return episodes that have a transcript but no primary category assigned yet."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        SELECT filename, podcast, episode
        FROM episodes
        WHERE (category_primary IS NULL OR category_primary = '')
          AND json_data IS NOT NULL
        ORDER BY created_at DESC
    ''')
    rows = cursor.fetchall()
    conn.close()
    return [{"filename": r[0], "podcast": r[1], "episode": r[2]} for r in rows]


def migrate_json_to_db():
    """Reads all JSON files from global EXPORT_DIR and inserts them into DB."""
    if not os.path.exists(EXPORT_DIR):
        print("Export dir not found, skipping migration.")
        return

    print("Starting migration of JSON files to DB...")
    count = 0
    for filename in os.listdir(EXPORT_DIR):
        if filename.endswith("_analysis.json"):
            path = os.path.join(EXPORT_DIR, filename)

            file_size = os.path.getsize(path)
            if file_size == 0 or file_size < 100:
                print(f"Skipping small file during migration: {filename} (Size: {file_size} bytes)")
                continue

            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)

                if "filename" not in data:
                    data["filename"] = filename.replace("_analysis.json", "")

                insert_episode(data)

                mark_as_processed(
                    file_url=f"migrated://{filename}",
                    file_name=data.get("filename", filename),
                    podcast_name=data.get("podcast", "Unknown"),
                    episode_title=data.get("episode", "Unknown"),
                    status="migrated"
                )

                count += 1
            except json.JSONDecodeError:
                print(f"Skipping corrupted JSON file: {filename}")
            except Exception as e:
                print(f"Failed to migrate {filename}: {e}")

    print(f"Migration completed. Processed {count} files.")


def create_user(username, hashed_password):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    try:
        cursor.execute("INSERT INTO users (username, hashed_password) VALUES (?, ?)", (username, hashed_password))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()

def get_user_by_username(username):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT username, hashed_password FROM users WHERE username = ?", (username,))
    row = cursor.fetchone()
    conn.close()

    if row:
        return {"username": row[0], "hashed_password": row[1]}
    return None

# Initialize on import
init_db()
