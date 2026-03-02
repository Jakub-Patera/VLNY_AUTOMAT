import os
import json
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

SCOPES = ['https://www.googleapis.com/auth/spreadsheets']

class SheetsClient:
    def __init__(self):
        self.sheet_id = os.getenv("GOOGLE_SHEET_ID")
        self.creds = None
        
        # Check if we have the necessary config
        if not self.sheet_id:
            print("⚠️ GOOGLE_SHEET_ID nenalezeno v .env - Zápis do tabulek je vypnutý.")
            return

        # Token path stores the user's access and refresh tokens
        token_path = os.getenv("GOOGLE_OAUTH_TOKEN_JSON", "data/token.json")
        creds_path = os.getenv("GOOGLE_OAUTH_CREDENTIALS_JSON", "data/credentials.json")

        if os.path.exists(token_path):
            try:
                self.creds = Credentials.from_authorized_user_file(token_path, SCOPES)
            except Exception as e:
                print(f"⚠️ Chyba při načítání token.json: {e}")

        # If there are no (valid) credentials available, let the user log in.
        if not self.creds or not self.creds.valid:
            if self.creds and self.creds.expired and self.creds.refresh_token:
                try:
                    self.creds.refresh(Request())
                except Exception as e:
                    print(f"⚠️ Nelze obnovit token: {e}")
                    self.creds = None
            
            if not self.creds:
                if not os.path.exists(creds_path):
                    print(f"⚠️ Soubor {creds_path} nenalezen! Stáhni si ho podle návodu k OAuth 2.0 a ulož ho tam.")
                    print("Zápis do tabulek je vypnutý.")
                    return
                try:
                    # Let the user authenticate via browser
                    print("Zjistil jsem chybějící oprávnění pro Google Sheets - Otevírám prohlížeč pro přihlášení OAuth...")
                    flow = InstalledAppFlow.from_client_secrets_file(creds_path, SCOPES)
                    
                    # Specify a fixed port to avoid issues in some environments
                    self.creds = flow.run_local_server(port=0)
                    
                    # Save the credentials for the next run
                    with open(token_path, 'w') as token:
                        token.write(self.creds.to_json())
                    print("✅ Úspěšně přihlášeno k Google Sheets!")
                except Exception as e:
                    print(f"⚠️ Nepodařilo se přihlásit OAuth: {e}")
                    return

        try:
            self.service = build('sheets', 'v4', credentials=self.creds)
            print("✅ Připojení na Google Sheets navázáno (OAuth).")
            self._ensure_headers()
        except Exception as e:
            print(f"⚠️ Nepodařilo se připojit na sheets: {e}")
            self.service = None

    def _ensure_headers(self):
        """Zkontroluje, jestli má tabulka hlavičku, pokud ne, vytvoří ji"""
        if not self.service or not self.sheet_id:
            return
            
        try:
            sheet = self.service.spreadsheets()
            result = sheet.values().get(spreadsheetId=self.sheet_id, range="A1:I1").execute()
            values = result.get('values', [])
            
            if not values:
                headers = [["Soubor", "Podcast", "Epizoda", "Hlavní kat.", "Vedlejší kat.", "Shrnutí", "Klíčová slova", "Počet kapitol", "Datum"]]
                body = {'values': headers}
                sheet.values().update(
                    spreadsheetId=self.sheet_id, 
                    range="A1:I1",
                    valueInputOption="RAW", 
                    body=body
                ).execute()
                print("📝 Vytvořena hlavička tabulky")
        except Exception as e:
            print(f"⚠️ Chyba při kontrole hlavičky: {e}")

    def get_fully_categorized_filenames(self):
        """Vrátí set názvů souborů, které už v tabulce jsou a mají vyplněnou Hlavní kat. (sloupec D)"""
        if not self.service or not self.sheet_id:
            return set()
            
        try:
            sheet = self.service.spreadsheets()
            # Stáhne sloupce A (Soubor) až D (Hlavní kat.)
            result = sheet.values().get(spreadsheetId=self.sheet_id, range="A:D").execute()
            values = result.get('values', [])
            
            categorized = set()
            for row in values:
                # Ošetříme, že řádek má alespoň 4 sloupce (A=0, B=1, C=2, D=3)
                if len(row) > 3 and row[0].strip() and row[3].strip():
                    categorized.add(row[0].strip())
            
            return categorized
        except Exception as e:
            print(f"⚠️ Chyba při čtení existujících kategorií: {e}")
            return set()

    def upsert_episode(self, episode_data: dict):
        """Zapíše, nebo přepíše záznam o epizodě podle jména souboru"""
        if not self.service or not self.sheet_id:
            return
            
        try:
            filename = episode_data.get("filename")
            podcast = episode_data.get("podcast", "")
            episode = episode_data.get("episode", "")
            
            analysis = episode_data.get("analysis", {}) or {}
            cat_primary = analysis.get("category_primary") or ""
            cat_secondary = ", ".join(analysis.get("category_secondary") or [])
            summary = analysis.get("summary") or ""
            keywords = ", ".join(analysis.get("keywords") or [])
            chapter_count = len(analysis.get("chapters") or [])
            date_str = analysis.get("date") or "" # optionally pass date
            
            row_data = [
                filename, podcast, episode, cat_primary, cat_secondary, 
                summary, keywords, chapter_count, date_str
            ]

            sheet = self.service.spreadsheets()
            
            # Najít, jestli řádek už existuje (sloupec A)
            result = sheet.values().get(spreadsheetId=self.sheet_id, range="A:I").execute()
            values = result.get('values', [])
            
            row_index = -1
            for i, row in enumerate(values):
                # Ošetření, že řádek má alespoň 1 prvek a není prázdný
                if row and len(row) > 0 and row[0] == filename:
                    row_index = i + 1 # Sheets formatuje od 1
                    break
                    
            body = {'values': [row_data]}
            
            if row_index > 0:
                # UPDATE - Soubor už v tabulce byl, přepíšeme ho
                range_name = f"A{row_index}:I{row_index}"
                sheet.values().update(
                    spreadsheetId=self.sheet_id, 
                    range=range_name,
                    valueInputOption="USER_ENTERED", 
                    body=body
                ).execute()
                print(f"📊 Google Sheets: Aktualizován řádek {row_index} pro {filename}")
            else:
                # APPEND - Nový soubor, přidáme na konec
                sheet.values().append(
                    spreadsheetId=self.sheet_id, 
                    range="A:I",
                    valueInputOption="USER_ENTERED", 
                    body=body
                ).execute()
                print(f"📊 Google Sheets: Přidán nový řádek pro {filename}")
                
        except Exception as e:
            import traceback
            traceback.print_exc()
            print(f"⚠️ Google Sheets chyba při zápsiu: {e}")
