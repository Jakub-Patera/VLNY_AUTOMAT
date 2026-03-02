import os
import json
from google import genai
from google.genai import types
from dotenv import load_dotenv
from typing import List, Dict, Optional

load_dotenv()

class Analyzer:
    def __init__(self):
        self.gemini_key = os.getenv("GEMINI_API_KEY")

        self.gemini_client = None
        if not self.gemini_key or "your_gemini" in self.gemini_key:
            raise ValueError("GEMINI_API_KEY not found or invalid in environment variables")

        self.gemini_client = genai.Client(api_key=self.gemini_key)

    def analyze_transcript(self, simplified_transcript, categories: Optional[List[Dict]] = None):
        """
        Analyze a transcript with Gemini.
        If `categories` is provided (list of {slug, name, definition}), Gemini will also
        suggest category_primary (str) and category_secondary (list of 1-2 str slugs).
        """

        category_instruction = ""
        category_json_keys = ""
        category_example = ""

        if categories:
            slugs = [c["slug"] for c in categories]
            definitions = "\n".join(
                f"         • {c['slug'].upper()}: {c.get('definition', '')}"
                for c in categories
            )
            category_instruction = f"""
        5. Urči kategorii obsahu podle těchto přesných slugů: {', '.join(slugs)}
           Definice kategorií:
{definitions}

           Pravidla:
           - 'category_primary': přesně JEDEN slug — nejvýstižnější kategorie pro celý obsah
           - 'category_secondary': seznam 1–2 slugů — vedlejší témata (nesmí být shodné s hlavní kategorií)
           - Používej VÝHRADNĚ slugy z výše uvedeného seznamu ({', '.join(slugs)})
"""
            category_json_keys = ", 'category_primary', 'category_secondary'"
            category_example = f',\n            "category_primary": "{slugs[0]}",\n            "category_secondary": ["{slugs[1] if len(slugs) > 1 else slugs[0]}"]'

        prompt = f"""
        Analyzuj následující přepis audia a vytvoř:
        1. Stručné shrnutí celého rozhovoru (odstavec).
        2. Tři (3) klíčová, zajímavá nebo kontroverzní témata/sdělení z rozhovoru. Pro každé vytvoř poutavý titulek a krátký perex (vysvětlení).
        3. Seznam kapitol (témat) s jejich přibližným časem začátku v sekundách.
        4. Seznam relevantních klíčových slov (tagů).{category_instruction}

        Přepis s časovými značkami:
        {json.dumps(simplified_transcript, indent=2)}

        Odpověz VÝHRADNĚ ve formátu JSON s těmito klíči: 'summary', 'highlights', 'chapters', 'keywords'{category_json_keys}.
        - 'summary': string (celkové shrnutí).
        - 'highlights': seznam 3 objektů, každý má 'title' a 'perex'.
        - 'chapters': seznam objektů s klíči 'title' a 'start_time'.
        - 'keywords': seznam stringů.{f"""
        - 'category_primary': string — jeden slug z povolených kategorií.
        - 'category_secondary': seznam 1–2 stringů — vedlejší slugy.""" if categories else ""}

        Všechny texty musí být v ČEŠTINĚ.

        Příklad:
        {{
            "summary": "Tento rozhovor se zabývá...",
            "highlights": [
                {{"title": "Budoucnost AI", "perex": "Host vysvětluje, jak AI změní..."}},
                {{"title": "Etické otázky", "perex": "Diskuze se stočila k..."}},
                {{"title": "Nové technologie", "perex": "Byla představena nová..."}}
            ],
            "chapters": [{{"title": "Úvod", "start_time": 0}}, {{"title": "Hlavní téma", "start_time": 45.5}}],
            "keywords": ["ai", "přepis", "technologie"]{category_example}
        }}
        """

        models_to_try = [
            'gemini-1.5-flash',
            'gemini-1.5-flash-001',
            'gemini-1.5-flash-002',
            'gemini-1.5-pro',
            'gemini-1.5-pro-001',
            'gemini-1.5-pro-002',
            'gemini-2.0-flash-exp',
            'gemini-2.0-flash',
        ]

        import time

        last_error = None

        for model_name in models_to_try:
            print(f"Trying Gemini ({model_name}) for analysis...")

            max_retries = 3
            for attempt in range(max_retries):
                try:
                    response = self.gemini_client.models.generate_content(
                        model=model_name,
                        contents=prompt,
                        config=types.GenerateContentConfig(
                            response_mime_type='application/json',
                        ),
                    )
                    if response and response.text:
                        print(f"Success with {model_name}!")
                        return json.loads(response.text)

                except Exception as e:
                    last_error = e
                    error_msg = str(e)
                    print(f"Gemini API Error with {model_name} (Attempt {attempt+1}/{max_retries}): {error_msg}")

                    if "429" in error_msg:
                        wait_time = (attempt + 1) * 20  # 20s, 40s, 60s
                        print(f"⚠️ Quota exceeded. Waiting {wait_time}s before retry...")
                        time.sleep(wait_time)
                        continue

                    if "404" in error_msg:
                        break

                    break

        if last_error and "429" in str(last_error):
            raise ValueError("Všechny dostupné Gemini modely hlásí vyčerpaný limit (Quota exceeded). "
                             "V bezplatné verzi Google omezuje počet požadavků. "
                             "Zkuste to prosím za chvíli nebo zkontrolujte svůj limit v Google AI Studio.")

        raise last_error if last_error else ValueError("Nepodařilo se spojit s žádným Gemini modelem.")
