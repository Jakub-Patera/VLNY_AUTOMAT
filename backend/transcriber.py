import os
from deepgram import DeepgramClient
from dotenv import load_dotenv
import json

load_dotenv()

class Transcriber:
    def __init__(self):
        self.api_key = os.getenv("DEEPGRAM_API_KEY")
        if not self.api_key:
            raise ValueError("DEEPGRAM_API_KEY not found in environment variables")
        self.client = DeepgramClient(api_key=self.api_key)

    async def transcribe_audio(self, file_path: str):
        try:
            import asyncio
            loop = asyncio.get_running_loop()

            def _sync_transcribe():
                with open(file_path, "rb") as file:
                    buffer_data = file.read()

                # Deepgram v5.x uses client.listen.v1.media.transcribe_file
                # Standard options are passed as keyword arguments
                # Using nova-2 with explicit Czech language for better results
                return self.client.listen.v1.media.transcribe_file(
                    request={"buffer": buffer_data},
                    model="nova-2",
                    language="cs",
                    smart_format=True,
                    utterances=True,
                    punctuate=True,
                    diarize=True,
                )

            response = await loop.run_in_executor(None, _sync_transcribe)
            
            print(f"Deepgram response received. Structure type: {type(response)}")
            
            # Convert response to dictionary/JSON
            # In v5, it's a Pydantic model
            if hasattr(response, "to_json"):
                 json_res = response.to_json()
                 return json_res
            if hasattr(response, "model_dump_json"):
                json_res = response.model_dump_json()
                return json_res
            
            return json.dumps(response, default=lambda o: o.__dict__)

        except Exception as e:
            print(f"Deepgram Error: {e}")
            raise e

# Utility function to extract simplified transcript with timestamps
def simplify_transcript(dg_response_json):
    import json
    print(f"Simplifying transcript. JSON length: {len(dg_response_json)}")
    data = json.loads(dg_response_json)
    
    # Debug: Check if 'results' is present
    if "results" not in data:
        print("DEBUG: 'results' key missing in Deepgram response")
        return []
    
    results = data.get("results", {})
    channels = results.get("channels", [])
    if not channels:
        print("DEBUG: 'channels' is empty")
        return []
    
    alternatives = channels[0].get("alternatives", [])
    if not alternatives:
        print("DEBUG: 'alternatives' is empty")
        return []
    
    words = alternatives[0].get("words", [])
    
    # If words are empty, try fallback to transcript or utterances
    if not words:
        transcript_text = alternatives[0].get("transcript", "")
        if transcript_text:
            print("DEBUG: Words empty, but transcript text found.")
            return [{"start": 0, "text": transcript_text}]
        print(f"DEBUG: Found {len(words)} words in transcript")
        return []
    
    print(f"DEBUG: Found {len(words)} words in transcript")
    
    # We can also use utterances if available, but let's stick to words for precise timestamps or chunks
    # For a readable transcript, we might want to chunk these.
    
    lines = []
    current_line = []
    start_time = 0
    
    for i, word in enumerate(words):
        if not current_line:
            start_time = word["start"]
        
        current_line.append(word["punctuated_word"] if "punctuated_word" in word else word["word"])
        
        # Create a new line every 10 words or if there is a long pause
        if len(current_line) >= 15 or (i < len(words) - 1 and words[i+1]["start"] - word["end"] > 1.5):
            lines.append({
                "start": start_time,
                "text": " ".join(current_line)
            })
            current_line = []
            
    if current_line:
        lines.append({
            "start": start_time,
            "text": " ".join(current_line)
        })
        
    return lines
