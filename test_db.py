import sqlite3
import json
conn = sqlite3.connect("data/automation.db")
c = conn.cursor()
c.execute("SELECT json_data FROM episodes WHERE filename = 'ai 20 v-3.mp4'")
jd = c.fetchone()[0]
print(json.dumps(json.loads(jd), indent=2, ensure_ascii=False))
