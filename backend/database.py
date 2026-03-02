import sqlite3
import os
import json
from datetime import datetime
from typing import List, Dict, Any

DB_PATH = os.getenv("DB_PATH", "data/automation.db")
EXPORT_DIR = "exports"

# Ensure data directory exists
os.makedirs("data", exist_ok=True)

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
    
    # NEW: Table for storing full analysis data (with categories)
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
    
    # Safe migration for existing tables (won't crash if they already exist)
    try:
        cursor.execute("ALTER TABLE episodes ADD COLUMN category_primary TEXT")
        cursor.execute("ALTER TABLE episodes ADD COLUMN category_secondary_1 TEXT")
        cursor.execute("ALTER TABLE episodes ADD COLUMN category_secondary_2 TEXT")
    except sqlite3.OperationalError:
        pass # Columns already exist
        
    # NEW: Virtual table for FTS5 search
    # Recreate table to ensure correct schema (standard FTS5, no external content)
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
        
    # NEW: Users table for auth
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            hashed_password TEXT NOT NULL,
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
        # 1. Exact match (incoming filename, e.g. "video.mp4")
        query += ' OR file_name = ?'
        args.append(filename)
        
        base_name = os.path.splitext(filename)[0]
        
        # 2. Match stem in DB (e.g. record is "video")
        query += ' OR file_name = ?'
        args.append(base_name)
        
        # 3. Match with any extension in DB (e.g. record is "video.mp3")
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

# --- New Functions for Search & content ---

def insert_episode(data: Dict[str, Any]):
    """Insert or update episode analysis in DB and update FTS index."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    filename = data.get("filename")
    podcast = data.get("podcast", "")
    episode_title = data.get("episode", "")
    json_str = json.dumps(data, ensure_ascii=False)
    
    # Prepare text for FTS
    analysis = data.get("analysis", {})
    summary = analysis.get("summary", "")
    
    highlights_text = ""
    for h in analysis.get("highlights", []):
        highlights_text += f"{h.get('title', '')} {h.get('perex', '')} "
        
    transcript_text = ""
    # Support both simplifed list of dicts and raw text if needed
    if isinstance(data.get("transcript"), list):
        transcript_text = " ".join([t.get("text", "") for t in data["transcript"]])
    
    keywords_text = " ".join(analysis.get("keywords", []))
    
    category_primary = analysis.get("category_primary")
    category_secondary = analysis.get("category_secondary", [])
    cat_sec_1 = category_secondary[0] if len(category_secondary) > 0 else None
    cat_sec_2 = category_secondary[1] if len(category_secondary) > 1 else None
    
    try:
        # Upsert into episodes table
        cursor.execute('''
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
        
        episode_id = cursor.lastrowid
        if not episode_id:
             # If update happened, fetch ID
             cursor.execute('SELECT id FROM episodes WHERE filename = ?', (filename,))
             episode_id = cursor.fetchone()[0]
             
        # Update FTS index
        # FTS5 external content tables need manual sync triggers or manual updates.
        # Here we just delete and re-insert for simplicity as update frequency is low.
        cursor.execute('DELETE FROM episodes_fts WHERE rowid = ?', (episode_id,))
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
    
    # FTS5 Match query
    # We select from FTS but join with main table to get metadata
    # highlight() function adds <b> tags around matches
    try:
        cursor.execute('''
            SELECT 
                e.filename, 
                e.podcast, 
                e.episode,
                e.category_primary,
                e.category_secondary_1,
                e.category_secondary_2,
                snippet(episodes_fts, 3, '<b>', '</b>', '...', 64) as preview
            FROM episodes_fts f
            JOIN episodes e ON f.rowid = e.id
            WHERE episodes_fts MATCH ? 
            ORDER BY rank
            LIMIT 50
        ''', (query,))
        
        results = []
        for row in cursor.fetchall():
            results.append({
                "filename": row[0],
                "podcast": row[1],
                "episode": row[2],
                "category_primary": row[3],
                "category_secondary_1": row[4],
                "category_secondary_2": row[5],
                "preview": row[6]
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
    
    # Verify count
    cursor.execute('SELECT COUNT(*) FROM episodes')
    total = cursor.fetchone()[0]
    
    # To get keywords we still need to parse JSONs or store keywords in a separate table.
    # For now, let's iterate over JSONs in DB (faster than files)
    cursor.execute('SELECT json_data FROM episodes')
    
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

def get_episode_detail(filename: str):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('SELECT json_data FROM episodes WHERE filename = ?', (filename,))
    row = cursor.fetchone()
    conn.close()
    
    if row:
        return json.loads(row[0])
    return None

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
            
            # Skip empty files
            file_size = os.path.getsize(path)
            if file_size == 0 or file_size < 100: # Also skip suspiciously small files
                print(f"Skipping small file during migration: {filename} (Size: {file_size} bytes)")
                continue
                
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    
                # Ensure filename inside JSON matches (or use filename from disk)
                if "filename" not in data:
                    # Strip extension completely for migration to be format-agnostic
                    data["filename"] = filename.replace("_analysis.json", "") 
                
                insert_episode(data)
                
                # ALSO mark as processed in `processed_files` to prevent re-download/re-process
                # We don't have the original URL, so we use a placeholder or check if filename exists
                mark_as_processed(
                    file_url=f"migrated://{filename}", # Placeholder URL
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
        cursor.execute('INSERT INTO users (username, hashed_password) VALUES (?, ?)', (username, hashed_password))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()

def get_user_by_username(username):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('SELECT username, hashed_password FROM users WHERE username = ?', (username,))
    row = cursor.fetchone()
    conn.close()
    
    if row:
        return {"username": row[0], "hashed_password": row[1]}
    return None

# Initialize on import
init_db()
