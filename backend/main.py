import os
import json
import shutil
import uuid
import asyncio
import requests
import json
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from fastapi import FastAPI, UploadFile, File, HTTPException, Depends, status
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
    migrate_json_to_db,
<<<<<<< HEAD
    seed_categories,
    get_categories,
    update_episode_categories,
    get_uncategorized_episodes,
=======
    get_all_episodes,
    update_episode_categories
>>>>>>> origin/main
)
from .contember_client import ContemberClient
from .converter import convert_video_to_mp3
from .sheets_client import SheetsClient
from dotenv import load_dotenv

VLNY_CATEGORIES = [
    {"slug": "politika", "name": "Politika", "definition": "Politická témata, volby, zákony, kauzy."},
    {"slug": "byznys", "name": "Byznys", "definition": "Firmy, startupy, finance, investice."},
    {"slug": "lifestyle", "name": "Lifestyle", "definition": "Životní styl, móda, cestování, jídlo."},
    {"slug": "sport", "name": "Sport", "definition": "Sportovní události, výsledky, rozhovory se sportovci."},
    {"slug": "zabava", "name": "Zábava", "definition": "Filmy, seriály, hry, hudba, humor."},
    {"slug": "media", "name": "Média", "definition": "Média, sociální sítě, tvůrci, podcasty, novinařina."}
]

load_dotenv()

# ---------------------------------------------------------------------------
# Category definitions — seeded on startup
# ---------------------------------------------------------------------------
VLNY_CATEGORIES = [
    {
        "slug": "politika",
        "name": "Politika",
        "definition": (
            "Obsah týkající se veřejné moci, vládnutí, státních institucí, legislativy, "
            "voleb, geopolitiky a veřejné správy na národní i mezinárodní úrovni. "
            "Patří sem: česká a evropská politika, zahraniční politika, geopolitika, "
            "bezpečnost, NATO, válka, obrana, veřejné finance, politické ideologie."
        ),
        "keywords": "vláda, zákon, parlament, EU, prezident, volby, regulace, státní, ministerstvo, geopolitika, bezpečnost",
    },
    {
        "slug": "byznys",
        "name": "Byznys",
        "definition": (
            "Obsah týkající se firem, podnikání, investic, ekonomiky trhu, managementu "
            "a podnikatelských strategií. Patří sem: rozhovory s podnikateli, strategie firem, "
            "startupy, investice, fondy, private equity, ekonomické trendy, leadership, management."
        ),
        "keywords": "firma, podnikání, trh, investice, startup, CEO, management, ekonomika, růst, akcie, byznys model",
    },
    {
        "slug": "lifestyle",
        "name": "Lifestyle",
        "definition": (
            "Obsah zaměřený na osobní život, hodnoty, vztahy, zdraví, cestování, "
            "osobní rozvoj a životní styl. Patří sem: cestování, jídlo, gastronomie, "
            "zdraví, well-being, osobní rozvoj, vztahy, kultura každodennosti."
        ),
        "keywords": "životní styl, cestování, vztahy, zdraví, osobní zkušenost, každodennost, kultura města",
    },
    {
        "slug": "sport",
        "name": "Sport",
        "definition": (
            "Obsah týkající se sportovních výkonů, soutěží, klubů, sportovní politiky "
            "a sportovní ekonomiky. Patří sem: fotbal, hokej, tenis, olympiáda, "
            "rozhovory se sportovci, sportovní management, analýzy zápasů."
        ),
        "keywords": "zápas, liga, klub, reprezentace, trenér, sportovec, turnaj, výkon",
    },
    {
        "slug": "zabava",
        "name": "Zábava",
        "definition": (
            "Obsah zaměřený primárně na zábavu, humor, popkulturu, celebrity "
            "a lehká témata bez analytické ambice. Patří sem: filmy, seriály, "
            "celebrity, popkultura, humor, virální fenomény."
        ),
        "keywords": "film, seriál, celebrita, show, popkultura, humor, influencer",
    },
    {
        "slug": "media",
        "name": "Média",
        "definition": (
            "Obsah týkající se médií jako oboru, žurnalistiky, mediální politiky, "
            "informačního prostoru a digitálních platforem. Patří sem: fungování médií, "
            "novinářská práce, dezinformace, sociální sítě, mediální regulace, podcastový trh."
        ),
        "keywords": "média, novinář, redakce, dezinformace, platforma, algoritmus, sociální sítě, mediální trh",
    },
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("Checking for necessary migrations...")
    migrate_json_to_db()
    seed_categories(VLNY_CATEGORIES)
    ensure_default_user()

    # Batch-categorize existing episodes, then run main automation loop
    asyncio.create_task(startup_categorize())
    asyncio.create_task(automation_loop())

    yield


app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

transcriber = Transcriber()
analyzer = Analyzer()
contember = ContemberClient()
sheets = SheetsClient()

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
    ensure_default_user,
)


class TranscriptItem(BaseModel):
    text: str
    start: float


class AnalysisRequest(BaseModel):
    transcript: List[TranscriptItem]


class UpdateCategoriesRequest(BaseModel):
    category_primary: str
    category_secondary: List[str]  # 1 or 2 items


# ---------------------------------------------------------------------------
# Auth endpoints
# ---------------------------------------------------------------------------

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


# ---------------------------------------------------------------------------
# Categories endpoints
# ---------------------------------------------------------------------------

@app.get("/categories")
def list_categories(current_user: User = Depends(get_current_user)):
    return {"categories": get_categories()}


@app.patch("/episodes/{filename}/categories")
def set_episode_categories(
    filename: str,
    request: UpdateCategoriesRequest,
    current_user: User = Depends(get_current_user),
):
    if len(request.category_secondary) < 1:
        raise HTTPException(status_code=400, detail="Alespoň 1 vedlejší kategorie je povinná.")
    if len(request.category_secondary) > 2:
        raise HTTPException(status_code=400, detail="Maximálně 2 vedlejší kategorie.")
    if request.category_primary in request.category_secondary:
        raise HTTPException(status_code=400, detail="Hlavní a vedlejší kategorie se nesmí shodovat.")

    success = update_episode_categories(
        filename, request.category_primary, request.category_secondary
    )
    if not success:
        raise HTTPException(status_code=404, detail="Epizoda nenalezena.")
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Transcription / Analysis endpoints
# ---------------------------------------------------------------------------

@app.post("/transcribe")
async def transcribe_audio(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    file_id = str(uuid.uuid4())
    extension = file.filename.split(".")[-1]
    safe_filename = f"{file_id}.{extension}"
    file_path = os.path.join(UPLOAD_DIR, safe_filename)

    try:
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
    print(f"Transcribing {original_filename}...")
    dg_response = await transcriber.transcribe_audio(file_path)
    simplified = simplify_transcript(dg_response)

    full_text = "\n".join([f"[{item['start']:.2f}] {item['text']}" for item in simplified])

    return {
        "filename": original_filename,
        "transcript": simplified,
        "full_text": full_text,
    }


@app.post("/analyze")
async def analyze_text(
    request: AnalysisRequest,
    current_user: User = Depends(get_current_user),
):
    try:
        print("Analyzing transcript via Gemini...")
        simplified = [{"text": i.text, "start": i.start} for i in request.transcript]
<<<<<<< HEAD

        # Pass categories so manual uploads also get auto-categorized
        categories = get_categories()
        analysis = analyzer.analyze_transcript(simplified, categories if categories else None)
=======
        
        analysis = analyzer.analyze_transcript(simplified, categories=VLNY_CATEGORIES)
>>>>>>> origin/main
        return {
            "summary": analysis.get("summary", ""),
            "highlights": analysis.get("highlights", []),
            "chapters": analysis.get("chapters", []),
            "keywords": analysis.get("keywords", []),
            "category_primary": analysis.get("category_primary"),
<<<<<<< HEAD
            "category_secondary": analysis.get("category_secondary", []),
=======
            "category_secondary": analysis.get("category_secondary", [])
>>>>>>> origin/main
        }

    except Exception as e:
        print(f"Analysis failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

<<<<<<< HEAD

# ---------------------------------------------------------------------------
# Helpers for categorization
# ---------------------------------------------------------------------------

async def _categorize_episode(loop, filename: str, transcript: list) -> bool:
    """
    Run Gemini categorization for a single episode and persist the result.
    Returns True on success.
    """
    categories = get_categories()
    if not categories or not transcript:
        return False

    analysis = await loop.run_in_executor(
        None, analyzer.analyze_transcript, transcript, categories
    )
    cat_primary = analysis.get("category_primary")
    cat_secondary = analysis.get("category_secondary", [])

    if not cat_primary:
        print(f"  ⚠️ Gemini returned no category for {filename}")
        return False

    await loop.run_in_executor(
        None, update_episode_categories, filename, cat_primary, cat_secondary
    )
    return True


# ---------------------------------------------------------------------------
# Startup: batch-categorize all existing episodes without a category
# ---------------------------------------------------------------------------

async def startup_categorize():
    """
    Runs once on startup.  For every episode that already has a transcript
    but is missing a primary category, call Gemini and store the result.
    Uses a 4-second delay between calls (~15 req/min — safe for free tier).
    """
    await asyncio.sleep(3)  # Give DB init a moment to settle

    uncategorized = get_uncategorized_episodes()
    if not uncategorized:
        print("✅ Startup: All episodes already have categories.")
        return

    print(f"🏷️ Startup: Categorizing {len(uncategorized)} episode(s) without categories...")
    loop = asyncio.get_running_loop()
    success = 0

    for ep in uncategorized:
        fname = ep["filename"]
        try:
            full_data = get_episode_detail(fname)
            if not full_data or not full_data.get("transcript"):
                print(f"  ⚠️ No transcript for {fname}, skipping.")
                continue

            ok = await _categorize_episode(loop, fname, full_data["transcript"])
            if ok:
                success += 1
                updated = get_episode_detail(fname)
                print(f"  ✅ {fname}: {updated.get('category_primary')} + {updated.get('category_secondary')}")

            await asyncio.sleep(4)  # ~15 req/min — safe for Gemini free tier

        except Exception as e:
            print(f"  ❌ Failed to categorize {fname}: {e}")
            await asyncio.sleep(10)  # Back off on error

    print(f"🏷️ Startup categorization done: {success}/{len(uncategorized)} episodes categorized.")


# ---------------------------------------------------------------------------
# Automation background loop
# ---------------------------------------------------------------------------
=======
async def sync_db_to_sheets():
    print("🔄 Spouštím zpětnou synchronizaci lokálně uložených dat do Google Sheets...")
    loop = asyncio.get_running_loop()
    all_episodes = await loop.run_in_executor(None, get_all_episodes)
    
    if not all_episodes:
        print("ℹ️ Žádná lokální data k synchronizaci nenalezena.")
        return
        
    processed_count = 0
    
    # Grab already categorized filenames to avoid re-running Gemini for rows that exist in Sheets
    already_categorized_in_sheets = await loop.run_in_executor(None, sheets.get_fully_categorized_filenames)
    if already_categorized_in_sheets:
        print(f"ℹ️ Načteno {len(already_categorized_in_sheets)} existujících plně zkategorizovaných záznamů z Google Sheets.")

    for ep_data in all_episodes:
        # Původní verze aplikace ukládaly JSON s odlišnou strukturou proti dnešku. 
        # Zabezpečíme, aby aspoň filename byl vždy dostupný pro row_match
        filename = ep_data.get("filename", "Neznámý soubor")
        
        # Check if legacy data is missing categorization but has a summary or keywords we can use
        analysis = ep_data.get("analysis", {}) or {}
        
        # Ošetření: Pokud soubor už v tabulce kategorizovaný je, případně chybí jen v lokální DB, 
        # přeskočíme dotazování Gemini, ať nespálíme limity.
        needs_categorization = not analysis.get("category_primary") and filename not in already_categorized_in_sheets

        if needs_categorization:
            summary_text = analysis.get("summary", "")
            if not summary_text:
                keywords = analysis.get("keywords") or []
                chapters = [c.get("title", "") for c in (analysis.get("chapters") or [])]
                full_text = f"Klíčová slova: {', '.join(keywords)}. Probíraná témata: {', '.join(chapters)}."
                summary_text = full_text if len(full_text) > 30 else ""
                
            if summary_text:
                print(f"✨ Zpětná kategorizace chybějící záznamu: {filename}...")
                try:
                    def get_cats():
                        return analyzer.analyze_categories_only(summary_text, VLNY_CATEGORIES)
                    
                    cat_data = await loop.run_in_executor(None, get_cats)
                    
                    # Apply safely back to ep_data
                    analysis["category_primary"] = cat_data.get("category_primary")
                    analysis["category_secondary"] = cat_data.get("category_secondary", [])
                    ep_data["analysis"] = analysis
                    
                    # Make sure categories exist at top level if needed by sheets
                    ep_data["category_primary"] = cat_data.get("category_primary")
                    
                    # Update Database
                    await loop.run_in_executor(
                        None, 
                        update_episode_categories, 
                        filename, 
                        cat_data.get("category_primary"), 
                        cat_data.get("category_secondary", []), 
                        ep_data
                    )
                    print(f"✅ Přidány kategorie pro {filename}")
                    
                    processed_count += 1
                    
                    import time
                    if processed_count % 3 == 0:
                        print("⏳ Dosaženo dávky 3 nově kategorizovaných souborů. Čekám 60 sekund pro zchlazení API limitů Google Gemini...")
                        time.sleep(60)
                    else:
                        print("⏳ Krátká pauza (10s) mezi dotazy...")
                        time.sleep(10)
                        
                except Exception as e:
                    print(f"⚠️ Nepodařilo se doposkládat kategorie pro {filename}: {e}")
        
        print(f"🔄 Syncing record: {filename}...")
        try:
            await loop.run_in_executor(None, sheets.upsert_episode, ep_data)
            import time
            time.sleep(2) # 2 sekundy pauza mezi požadavky na Google Sheets (limit 60/minuta)
        except Exception as e:
            print(f"⚠️ Chyba při sync {filename}: {e}")
            
    print("✅ Zpětná synchronizace do Google Sheets dokončena.")

# --- Automation Background Task ---
>>>>>>> origin/main

async def automation_loop():
    print("🤖 Automation Robot started...")
    # Run a one-time backward sync on boot
    await sync_db_to_sheets()
    
    while True:
        try:
            loop = asyncio.get_running_loop()

            files = await loop.run_in_executor(None, contember.get_final_files)

            for file in files:
                url = file["url"]
                filename = file["file_name"]
                podcast = file["podcast_name"]
                episode = file["episode_title"]

                # ----------------------------------------------------------
                # Case 1: Transcript already in DB — only add categories if missing
                # ----------------------------------------------------------
                existing = get_episode_detail(filename)

                if existing:
                    if existing.get("category_primary"):
                        # Fully done — ensure processed_files record exists, skip
                        mark_as_processed(url, filename, podcast, episode)
                        continue

                    # Has transcript but no categories → cheap Gemini call only
                    print(f"📊 Automation: Transcript exists, adding categories: {filename}")
                    try:
                        ok = await _categorize_episode(loop, filename, existing.get("transcript", []))
                        if ok:
                            updated = get_episode_detail(filename)
                            print(f"✅ Automation: {filename} → "
                                  f"{updated.get('category_primary')} + {updated.get('category_secondary')}")
                            # Sync updated categories to Google Sheets
                            await loop.run_in_executor(None, sheets.upsert_episode, updated)
                    except Exception as e:
                        print(f"❌ Automation: Categorization failed for {filename}: {e}")

                    mark_as_processed(url, filename, podcast, episode)
                    await asyncio.sleep(5)  # Short wait — no heavy processing
                    continue

                # ----------------------------------------------------------
                # Case 2: Not in episodes table — check processed_files (edge case)
                # ----------------------------------------------------------
                if is_processed(url, filename):
                    continue

                # ----------------------------------------------------------
                # Case 3: Truly new — full pipeline
                # ----------------------------------------------------------
                print(f"📦 Automation: New file: {filename} ({podcast})")

                local_video_path = os.path.join(UPLOAD_DIR, f"{uuid.uuid4()}_{filename}")
<<<<<<< HEAD
                local_audio_path = None
=======
                
                def download_file():
                    with requests.get(url, stream=True, timeout=(10, 60)) as r:
                         r.raise_for_status()
                         with open(local_video_path, 'wb') as f:
                             for chunk in r.iter_content(chunk_size=8192):
                                 f.write(chunk)
>>>>>>> origin/main

                try:
                    # Download
                    print(f"⬇️ Downloading {filename}...")

                    def download_file():
                        with requests.get(url, stream=True) as r:
                            r.raise_for_status()
                            with open(local_video_path, "wb") as f:
                                for chunk in r.iter_content(chunk_size=8192):
                                    f.write(chunk)

                    await loop.run_in_executor(None, download_file)

                    # Convert
                    print(f"🎵 Converting {filename} to MP3...")
                    local_audio_path = await loop.run_in_executor(
                        None, convert_video_to_mp3, local_video_path
                    )
                    if not local_audio_path:
                        print("❌ Conversion failed.")
                        continue

                    # Transcribe
                    print(f"🧠 Transcribing {filename}...")
                    dg_response = await transcriber.transcribe_audio(local_audio_path)
                    simplified = await loop.run_in_executor(None, simplify_transcript, dg_response)
<<<<<<< HEAD

                    # Analyze + categorize in a single Gemini call
                    print(f"✨ Analyzing + categorizing {filename}...")
                    categories = get_categories()
                    analysis = await loop.run_in_executor(
                        None, analyzer.analyze_transcript, simplified, categories if categories else None
                    )

                    cat_primary = analysis.get("category_primary")
                    cat_secondary = analysis.get("category_secondary", [])

=======
                    
                    # Analyze with Gemini (Blocking -> Thread)
                    # Assuming analyzer.analyze_transcript uses blocking network calls to Gemini
                    print(f"✨ Automation: Generating Summary & Highlights for {filename}...")
                    
                    def analyze():
                        return analyzer.analyze_transcript(simplified, categories=VLNY_CATEGORIES)
                        
                    analysis = await loop.run_in_executor(None, analyze)
                    
                    # Prepare final data
>>>>>>> origin/main
                    full_data = {
                        "podcast": podcast,
                        "episode": episode,
                        "filename": filename,
                        "transcript": simplified,
                        "analysis": analysis,
                        "category_primary": cat_primary,
                        "category_secondary": cat_secondary,
                    }

                    await loop.run_in_executor(None, insert_episode, full_data)

                    base_name = os.path.splitext(filename)[0]
                    json_path = os.path.join(EXPORT_DIR, f"{base_name}_analysis.json")

                    def save_backup():
                        with open(json_path, "w", encoding="utf-8") as f:
                            json.dump(full_data, f, ensure_ascii=False, indent=2)

                    await loop.run_in_executor(None, save_backup)
                    await loop.run_in_executor(None, mark_as_processed, url, filename, podcast, episode)
<<<<<<< HEAD

                    # Push to Google Sheets (no-op if not configured)
                    full_data["processed_at"] = datetime.now().isoformat()
                    await loop.run_in_executor(None, sheets.upsert_episode, full_data)

                    print(f"✅ Automation: Done — {filename} [{cat_primary}]")

=======
                    
                    # Update Google Sheets via OAuth
                    await loop.run_in_executor(None, sheets.upsert_episode, full_data)
                    
                    print(f"✅ Automation: Successfully processed {filename}")
                    
>>>>>>> origin/main
                except Exception as e:
                    print(f"❌ Automation: Pipeline failed for {filename}: {e}")
                    import traceback
                    traceback.print_exc()

                finally:
                    for path in [local_video_path, local_audio_path]:
                        if path and os.path.exists(path):
                            try:
                                os.remove(path)
                            except:
                                pass

                # 30s wait only after a full pipeline run (Deepgram + Gemini rate limits)
                print("⏳ Waiting 30s before next file...")
                await asyncio.sleep(30)

        except Exception as e:
            print(f"❌ Automation: Loop error: {e}")

        await asyncio.sleep(300)


# ---------------------------------------------------------------------------
# Episode list / detail / search / stats
# ---------------------------------------------------------------------------

@app.get("/automation/list")
def list_automated_files(
    current_user: User = Depends(get_current_user),
    category: Optional[str] = None,
):
    import sqlite3
    from .database import DB_PATH

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    try:
        if category:
            cursor.execute(
                """SELECT filename, podcast, episode, created_at,
                          category_primary, category_secondary_1, category_secondary_2
                   FROM episodes
                   WHERE category_primary = ?
                      OR category_secondary_1 = ?
                      OR category_secondary_2 = ?
                   ORDER BY created_at DESC""",
                (category, category, category),
            )
        else:
            cursor.execute(
                """SELECT filename, podcast, episode, created_at,
                          category_primary, category_secondary_1, category_secondary_2
                   FROM episodes ORDER BY created_at DESC"""
            )
        rows = cursor.fetchall()
    except:
        rows = []
    conn.close()

    files = []
    for row in rows:
        secondary = [s for s in [row[5], row[6]] if s]
        files.append({
            "name": row[0],
            "sizeBytes": 0,
            "podcast": row[1],
            "episode": row[2],
            "processed_at": row[3],
            "category_primary": row[4],
            "category_secondary": secondary,
        })
    return {"files": files}


@app.get("/stats/global")
def get_stats(current_user: User = Depends(get_current_user)):
    return get_global_stats()


class SearchRequest(BaseModel):
    query: str


@app.post("/search")
def search(request: SearchRequest, current_user: User = Depends(get_current_user)):
    results = search_episodes(request.query)
    return {"results": results}


@app.get("/automation/detail")
def get_automation_detail(filename: str, current_user: User = Depends(get_current_user)):
    data = get_episode_detail(filename)
    if data:
        return data
    return {"error": "File not found"}


# Serve static files for the frontend
app.mount("/", StaticFiles(directory="frontend", html=True), name="frontend")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
