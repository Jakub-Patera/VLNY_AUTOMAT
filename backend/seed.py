import os
import sqlite3
from dotenv import load_dotenv
from .database import DB_PATH, mark_as_processed, migrate_json_to_db, EXPORT_DIR
from .contember_client import ContemberClient

load_dotenv()

def get_existing_filenames():
    """Get all filenames from episodes table."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT filename FROM episodes")
        return {row[0] for row in cursor.fetchall()}
    except Exception as e:
        print(f"Error fetching existing episodes: {e}")
        return set()
    finally:
        conn.close()

def seed_processed_files():
    print("🌱 Starting database seeding...")
    
    # 0. Check exports directory
    if os.path.exists(EXPORT_DIR):
        files = os.listdir(EXPORT_DIR)
        json_files = [f for f in files if f.endswith("_analysis.json")]
        print(f"📂 Debug: Found {len(json_files)} JSON files in {EXPORT_DIR}")
    else:
        print(f"⚠️ Debug: Export directory {EXPORT_DIR} not found context!")

    # 1. Force migration from JSON (since we created a new DB file)
    print("🔄 Running migration from JSONs...")
    migrate_json_to_db()

    # 2. Get existing analyses from DB (migrated from JSON)
    existing_files = get_existing_filenames()
    print(f"Found {len(existing_files)} analyzed episodes in DB.")
    
    if not existing_files:
        print("⚠️  No existing episodes found even after migration.")
        return

    # 3. Fetch all files from Contember
    client = ContemberClient()
    print("Fetching file list from Contember...")
    contember_files = client.get_final_files()
    print(f"Found {len(contember_files)} files in Contember.")
    
    # 4. Match and Mark
    seeded_count = 0
    for file in contember_files:
        filename = file['file_name']
        # Check against pure filename (e.g. video.mp4)
        # OR check against filename + .mp3 (since analyzer saves as mp3 sometimes)
        # Our migration logic: creates entry with filename=...
        
        # Try exact match
        if filename in existing_files:
            url = file['url']
            podcast = file['podcast_name']
            episode_title = file['episode_title']
            
            # Check if *already* processed in processed_files table? 
            # mark_as_processed does INSERT, so it might fail if UNIQUE constraint.
            # But mark_as_processed handles IntegrityError (ignores it).
            
            print(f"✅ Marking as processed: {filename}")
            mark_as_processed(url, filename, podcast, episode_title)
            seeded_count += 1
            continue

        # Try mapping .mp4 -> .mp3 (common pattern in our pipeline)
        # We download .mp4 but often process/save as .mp3? 
        # Actually database.insert_episode uses the filename from JSON.
        
    print(f"🎉 Seeding complete. Marked {seeded_count} files as processed.")


if __name__ == "__main__":
    seed_processed_files()
