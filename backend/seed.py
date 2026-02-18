import os
import sqlite3
from dotenv import load_dotenv
from .database import DB_PATH, mark_as_processed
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
    
    # 1. Get existing analyses from DB (migrated from JSON)
    existing_files = get_existing_filenames()
    print(f"Found {len(existing_files)} analyzed episodes in DB.")
    
    if not existing_files:
        print("⚠️  No existing episodes found. Make sure migrate_json_to_db() ran successfully.")
        return

    # 2. Fetch all files from Contember
    client = ContemberClient()
    print("Fetching file list from Contember...")
    contember_files = client.get_final_files()
    print(f"Found {len(contember_files)} files in Contember.")
    
    # 3. Match and Mark
    seeded_count = 0
    for file in contember_files:
        filename = file['file_name']
        if filename in existing_files:
            # Check if MP3 version exists too since filenames might differ by extension
            # But insert_episode logic in database.py uses filename from JSON or filename.replace
            # Let's trust exact match first.
            
            # The URL is needed for is_processed check
            url = file['url']
            podcast = file['podcast_name']
            episode = file['episode_title']
            
            print(f"✅ Marking as processed: {filename}")
            mark_as_processed(url, filename, podcast, episode)
            seeded_count += 1
            
    print(f"🎉 Seeding complete. Marked {seeded_count} files as processed.")

if __name__ == "__main__":
    seed_processed_files()
