"""
Google Sheets integration — writes one row per episode.

Setup (see CLAUDE.md for full guide):
  1. Create a Google Cloud service account and download the JSON key.
  2. Share your Google Sheet with the service account e-mail (Editor).
  3. Set GOOGLE_SERVICE_ACCOUNT_JSON=/path/to/key.json in .env
  4. Set GOOGLE_SHEET_ID=<spreadsheet-id> in .env   (the long ID from the URL)

If either env var is missing the client silently disables itself — the rest
of the application keeps working normally.
"""

import os
import json
from datetime import datetime
from typing import Dict, Any

try:
    import gspread
    from google.oauth2.service_account import Credentials
    _GSPREAD_AVAILABLE = True
except ImportError:
    _GSPREAD_AVAILABLE = False

SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]

# Column order — change here if you want a different layout
HEADER = [
    "Soubor",
    "Podcast",
    "Epizoda",
    "Hlavní kategorie",
    "Vedlejší kategorie",
    "Shrnutí",
    "Klíčová slova",
    "Počet kapitol",
    "Datum zpracování",
]


class SheetsClient:
    """
    Thin wrapper around gspread that upserts one row per episode.
    Idempotent: if a row for the filename already exists it is overwritten,
    otherwise a new row is appended.
    """

    def __init__(self):
        self.enabled = False
        self._sheet = None

        if not _GSPREAD_AVAILABLE:
            print("⚠️ Sheets: gspread not installed — Google Sheets export disabled. "
                  "Run: pip install gspread google-auth")
            return

        creds_path = os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
        sheet_id   = os.getenv("GOOGLE_SHEET_ID", "").strip()

        if not creds_path or not sheet_id:
            print("ℹ️ Sheets: GOOGLE_SERVICE_ACCOUNT_JSON or GOOGLE_SHEET_ID not set — "
                  "Google Sheets export disabled.")
            return

        if not os.path.exists(creds_path):
            print(f"⚠️ Sheets: credentials file not found at '{creds_path}' — "
                  "Google Sheets export disabled.")
            return

        try:
            creds = Credentials.from_service_account_file(creds_path, scopes=SCOPES)
            gc = gspread.Client(auth=creds)
            self._sheet = gc.open_by_key(sheet_id).sheet1
            self._ensure_header()
            self.enabled = True
            print("✅ Sheets: Google Sheets integration active.")
        except Exception as e:
            print(f"⚠️ Sheets: initialization failed — {e}")

    # ------------------------------------------------------------------

    def _ensure_header(self):
        """Write the header row if the sheet is completely empty."""
        try:
            first = self._sheet.row_values(1)
            if not first:
                self._sheet.append_row(HEADER, value_input_option="RAW")
                print("📊 Sheets: header row created.")
        except Exception as e:
            print(f"⚠️ Sheets: could not check/create header — {e}")

    def _build_row(self, data: Dict[str, Any]) -> list:
        analysis   = data.get("analysis", {}) or {}
        secondary  = data.get("category_secondary") or []
        chapters   = analysis.get("chapters", [])
        keywords   = analysis.get("keywords", [])
        created_at = data.get("processed_at") or data.get("created_at") or datetime.now().isoformat()

        return [
            data.get("filename", ""),
            data.get("podcast", ""),
            data.get("episode", ""),
            data.get("category_primary", "") or "",
            ", ".join(secondary),
            analysis.get("summary", ""),
            ", ".join(keywords),
            str(len(chapters)),
            str(created_at)[:19],  # trim microseconds
        ]

    # ------------------------------------------------------------------

    def upsert_episode(self, data: Dict[str, Any]):
        """
        Insert or update the row for this episode.
        Looks up by filename in column A.  Thread-safe to call from an executor.
        """
        if not self.enabled or not self._sheet:
            return

        filename = data.get("filename", "")
        if not filename:
            return

        row = self._build_row(data)

        try:
            try:
                cell = self._sheet.find(filename, in_column=1)
                # Row already exists → update in-place
                col_end = chr(ord("A") + len(HEADER) - 1)  # "I" for 9 cols
                self._sheet.update(f"A{cell.row}:{col_end}{cell.row}", [row])
                print(f"📊 Sheets: updated row {cell.row} for {filename}")
            except gspread.exceptions.CellNotFound:
                # New episode → append
                self._sheet.append_row(row, value_input_option="RAW")
                print(f"📊 Sheets: appended new row for {filename}")

        except Exception as e:
            print(f"❌ Sheets: upsert failed for {filename} — {e}")
