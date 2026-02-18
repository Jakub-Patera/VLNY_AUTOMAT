import os
import shutil
import uuid
import asyncio
import requests
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from fastapi import FastAPI, UploadFile, File, HTTPException, BackgroundTasks, Depends, status
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from .transcriber import Transcriber, simplify_transcript
from .analyzer import Analyzer
from .database import (
    is_processed, 
    mark_as_processed, 
    insert_episode, 
    search_episodes, 
    get_global_stats, 
    get_episode_detail,
    migrate_json_to_db
)
from .contember_client import ContemberClient
from .converter import convert_video_to_mp3
from dotenv import load_dotenv

load_dotenv()

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup logic
    print("Checking for necessary migrations...")
    migrate_json_to_db()
    ensure_default_user()
    
    # Start automation in background
    asyncio.create_task(automation_loop())
    
    yield
    # Shutdown logic (if any) can go here

app = FastAPI(lifespan=lifespan)

# Enable CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize components
transcriber = Transcriber()
analyzer = Analyzer()
contember = ContemberClient()

# Directories
UPLOAD_DIR = "uploads"
EXPORT_DIR = "exports"
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(EXPORT_DIR, exist_ok=True)

from pydantic import BaseModel
from typing import List, Optional

from fastapi.security import OAuth2PasswordRequestForm
from .auth import (
    Token, 
    User, 
    get_current_user, 
    create_access_token, 
    verify_password, 
    get_user_by_username, 
    ACCESS_TOKEN_EXPIRE_MINUTES,
    ensure_default_user
)

class TranscriptItem(BaseModel):
    text: str
    start: float

class AnalysisRequest(BaseModel):
    transcript: List[TranscriptItem]

@app.post("/token", response_model=Token)
async def login_for_access_token(form_data: OAuth2PasswordRequestForm = Depends()):
    user = get_user_by_username(form_data.username)
    if not user or not verify_password(form_data.password, user["hashed_password"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user["username"]}, expires_delta=access_token_expires
    )
    return {"access_token": access_token, "token_type": "bearer"}

@app.get("/users/me", response_model=User)
async def read_users_me(current_user: User = Depends(get_current_user)):
    return current_user

@app.post("/transcribe")
async def transcribe_audio(
    file: UploadFile = File(...), 
    current_user: User = Depends(get_current_user)
):
    # Create a unique filename
    file_id = str(uuid.uuid4())
    extension = file.filename.split(".")[-1]
    safe_filename = f"{file_id}.{extension}"
    file_path = os.path.join(UPLOAD_DIR, safe_filename)

    try:
        # Save uploaded file
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        return await process_audio_file(file_path, file.filename)

    except Exception as e:
        print(f"Error transcribing audio: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    
    finally:
        if os.path.exists(file_path):
            os.remove(file_path)

async def process_audio_file(file_path: str, original_filename: str):
    # 1. Transcribe only
    print(f"Transcribing {original_filename}...")
    dg_response = await transcriber.transcribe_audio(file_path)
    simplified = simplify_transcript(dg_response)

    # Return transcription and a plain text version for download
    full_text = "\n".join([f"[{item['start']:.2f}] {item['text']}" for item in simplified])

    return {
        "filename": original_filename,
        "transcript": simplified,
        "full_text": full_text
    }

@app.post("/analyze")
async def analyze_text(
    request: AnalysisRequest,
    current_user: User = Depends(get_current_user)
):
    try:
        print("Analyzing transcript via Gemini...")
        # Convert Pydantic items back to dicts for analyzer
        simplified = [{"text": i.text, "start": i.start} for i in request.transcript]
        
        analysis = analyzer.analyze_transcript(simplified)
        return {
            "summary": analysis.get("summary", ""),
            "highlights": analysis.get("highlights", []),
            "chapters": analysis.get("chapters", []),
            "keywords": analysis.get("keywords", [])
        }

    except Exception as e:
        print(f"Analysis failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# --- Automation Background Task ---

async def automation_loop():
    print("🤖 Automation Robot started...")
    while True:
        try:
            loop = asyncio.get_running_loop()
            
            # 1. List files from Contember (Blocking -> Thread)
            files = await loop.run_in_executor(None, contember.get_final_files)
            
            # 2. Process new files
            for file in files:
                url = file['url']
                filename = file['file_name']
                podcast = file['podcast_name']
                episode = file['episode_title']

                if is_processed(url, filename):
                    continue

                print(f"📦 Automation: Found new file: {filename} in {podcast}")
                
                 # Download (Blocking -> Thread)
                print(f"⬇️ Automation: Downloading {filename}...")
                local_video_path = os.path.join(UPLOAD_DIR, f"{uuid.uuid4()}_{filename}")
                
                def download_file():
                    with requests.get(url, stream=True) as r:
                         r.raise_for_status()
                         with open(local_video_path, 'wb') as f:
                             for chunk in r.iter_content(chunk_size=8192):
                                 f.write(chunk)

                try:
                    await loop.run_in_executor(None, download_file)
                except Exception as e:
                    print(f"❌ Automation: Download failed: {e}")
                    if os.path.exists(local_video_path):
                        os.remove(local_video_path)
                    continue

                # Convert to MP3 (Blocking -> Thread)
                print(f"🎵 Automation: Converting {filename} to MP3...")
                
                # convert_video_to_mp3 is CPU intensive too
                local_audio_path = await loop.run_in_executor(None, convert_video_to_mp3, local_video_path)
                
                if not local_audio_path:
                    print("❌ Automation: Conversion failed.")
                    if os.path.exists(local_video_path):
                        try:
                            os.remove(local_video_path)
                        except: pass
                    continue

                # Transcribe (Already Async in Transcriber)
                print(f"🧠 Automation: Analyzing {filename}...")
                try:
                    dg_response = await transcriber.transcribe_audio(local_audio_path)
                    simplified = await loop.run_in_executor(None, simplify_transcript, dg_response)
                    
                    # Analyze with Gemini (Blocking -> Thread)
                    # Assuming analyzer.analyze_transcript uses blocking network calls to Gemini
                    print(f"✨ Automation: Generating Summary & Highlights for {filename}...")
                    analysis = await loop.run_in_executor(None, analyzer.analyze_transcript, simplified)
                    
                    # Prepare final data
                    full_data = {
                        "podcast": podcast,
                        "episode": episode,
                        "filename": filename,
                        "transcript": simplified,
                        "analysis": analysis
                    }
                    
                    # Save to DB (Blocking SQLite -> Thread)
                    await loop.run_in_executor(None, insert_episode, full_data)
                    
                    # Save JSON backup (Blocking IO -> Thread)
                    base_name = os.path.splitext(filename)[0]
                    json_path = os.path.join(EXPORT_DIR, f"{base_name}_analysis.json")
                    
                    def save_backup():
                         with open(json_path, "w", encoding="utf-8") as f:
                            json.dump(full_data, f, ensure_ascii=False, indent=2)
                    
                    await loop.run_in_executor(None, save_backup)
                        
                    # Mark as processed in tracker DB (Blocking SQLite -> Thread)
                    await loop.run_in_executor(None, mark_as_processed, url, filename, podcast, episode)
                    
                    print(f"✅ Automation: Successfully processed {filename}")
                    
                except Exception as e:
                    print(f"❌ Automation: Analysis failed: {e}")
                    import traceback
                    traceback.print_exc()
                
                finally:
                    # Cleanup
                    if os.path.exists(local_video_path):
                         try:
                            os.remove(local_video_path)
                         except: pass
                    if os.path.exists(local_audio_path):
                         try:
                            os.remove(local_audio_path)
                         except: pass

                # Wait a bit between files to respect rate limits
                print("⏳ Automation: Waiting 30s before next file to respect API limits...")
                await asyncio.sleep(30)

        except Exception as e:
            print(f"❌ Automation: Loop error: {e}")
        
        # Check every 5 minutes
        await asyncio.sleep(300)



@app.get("/automation/list")
def list_automated_files(current_user: User = Depends(get_current_user)):
    # Fetch from SQLite DB instead of file system for consistency
    import sqlite3
    from .database import DB_PATH
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    # Check if episodes table exists to be safe during migration
    try:
        cursor.execute("SELECT filename, podcast, episode, created_at FROM episodes ORDER BY created_at DESC")
        rows = cursor.fetchall()
    except:
        rows = []
    conn.close()
    
    files = []
    for row in rows:
        files.append({
            "name": row[0], # filename
            "sizeBytes": 0, # Not vital
            "podcast": row[1],
            "episode": row[2],
            "processed_at": row[3]
        })
    return {"files": files}

@app.get("/stats/global")
def get_stats(current_user: User = Depends(get_current_user)):
    # Use DB for stats
    return get_global_stats()

class SearchRequest(BaseModel):
    query: str

@app.post("/search")
def search(request: SearchRequest, current_user: User = Depends(get_current_user)):
    # Use DB FTS5 search
    results = search_episodes(request.query)
    return {"results": results}

@app.get("/automation/detail")
def get_automation_detail(filename: str, current_user: User = Depends(get_current_user)):
    # Fetch from DB
    data = get_episode_detail(filename)
    if data:
        return data
        
    # Fallback to file system if not in DB (should not happen with migration)
    return {"error": "File not found"}

# Serve static files for the frontend
app.mount("/", StaticFiles(directory="frontend", html=True), name="frontend")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
Line:1-76
