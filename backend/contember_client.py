import os
import requests
from dotenv import load_dotenv

load_dotenv()

class ContemberClient:
    def __init__(self):
        self.url = os.getenv("CONTEMBER_URL")
        self.token = os.getenv("CONTEMBER_TOKEN")
        self.headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json"
        }

    def get_final_files(self):
        query = """
        query {
            listPodcast {
                name
                episodes(orderBy: [{publicationDate: desc}]) {
                    publicTitle
                    files(filter: { file: { category: { name: { contains: "Final" } } } }) {
                        file {
                            url
                            fileName
                            category {
                                name
                            }
                        }
                    }
                }
            }
        }
        """
        try:
            response = requests.post(self.url, json={"query": query}, headers=self.headers)
            response.raise_for_status()
            data = response.json()
            
            if "errors" in data:
                print(f"Contember GraphQL Errors: {data['errors']}")
                return []
            
            final_files = []
            podcasts = data.get("data", {}).get("listPodcast", [])
            for podcast in podcasts:
                podcast_name = podcast.get("name")
                for episode in podcast.get("episodes", []):
                    episode_title = episode.get("publicTitle")
                    for file_entry in episode.get("files", []):
                        file_data = file_entry.get("file")
                        if file_data and file_data.get("url"):
                            # Check if it's a video file (mp4 or mov)
                            ext = file_data["fileName"].split('.')[-1].lower()
                            if ext in ['mp4', 'mov']:
                                final_files.append({
                                    "url": file_data["url"],
                                    "file_name": file_data["fileName"],
                                    "podcast_name": podcast_name,
                                    "episode_title": episode_title
                                })
            return final_files
        except Exception as e:
            print(f"Error fetching from Contember: {e}")
            return []
