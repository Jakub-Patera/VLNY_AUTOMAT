# VLNY AUTOMAT - AI Audio Transcriber

Moderní aplikace pro přepis audia a jeho následnou analýzu pomocí AI.

## Technologie
- **Backend**: FastAPI (Python)
- **Transcription**: Deepgram Nova 3 (včetně časových značek)
- **Analysis**: OpenAI (Kapitoly a klíčová slova)
- **Frontend**: Vanilla HTML/JS/CSS (Moderní design s glassmorfismem)

## Požadavky
- Python 3.10+
- Deepgram API Key
- OpenAI API Key

## Instalace a spuštění

1. **Příprava prostředí**:
   ```bash
   python -m venv venv
   source venv/bin/activate  # Na Windows: venv\Scripts\activate
   pip install -r requirements.txt
   ```

2. **Nastavení API klíčů**:
   Vytvořte soubor `.env` a vložte do něj své klíče:
   ```env
   DEEPGRAM_API_KEY=vás_klíč
   OPENAI_API_KEY=vás_klíč
   ```

3. **Spuštění aplikace**:
   ```bash
   python -m backend.main
   ```
   Aplikace bude dostupná na `http://localhost:8000`.

## Funkce
- **Přesný přepis**: Využívá nejnovější model Nova 3 od Deepgramu.
- **Časové značky**: Každý blok textu má svou časovou značku pro snadnou orientaci.
- **Automatické kapitoly**: AI rozdělí nahrávku do logických témat.
- **Klíčová slova**: Rychlý přehled o obsahu nahrávky.




api key credentials: AIzaSyCwRwRlGBeSaSTZlto_-l-cv0FuUkAbOhA