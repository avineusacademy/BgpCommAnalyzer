from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import sqlite3
import csv
from io import StringIO

app = FastAPI()

# Allow CORS for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

DB_FILE = "communities.db"

def init_db():
    with sqlite3.connect(DB_FILE) as conn:
        c = conn.cursor()
        c.execute("""
        CREATE TABLE IF NOT EXISTS community_db (
            community TEXT PRIMARY KEY,
            tag TEXT NOT NULL
        )
        """)
        conn.commit()

init_db()

class RoutesRequest(BaseModel):
    routes: list[str]
    filter_tags: list[str] = []

@app.post("/upload_db_csv")
async def upload_db_csv(file: UploadFile = File(...)):
    content = await file.read()
    text = content.decode('utf-8')
    f = StringIO(text)

    # Try DictReader first, fallback to reader if no headers
    try:
        reader = csv.DictReader(f)
        headers = reader.fieldnames
        if not headers or "community" not in headers or "tag" not in headers:
            raise ValueError("CSV missing required headers 'community' and 'tag'")
        rows = []
        for row in reader:
            community = row.get("community")
            tag = row.get("tag")
            if community and tag:
                rows.append((community.strip(), tag.strip()))
    except Exception:
        # Fallback to csv.reader
        f.seek(0)
        reader = csv.reader(f)
        rows = []
        try:
            header = next(reader)
            # Check if header looks like community,tag (case-insensitive)
            if len(header) < 2 or (header[0].lower() != "community" or header[1].lower() != "tag"):
                # No valid header, treat first row as data
                f.seek(0)
                reader = csv.reader(f)
            for row in reader:
                if len(row) < 2:
                    continue
                community, tag = row[0].strip(), row[1].strip()
                rows.append((community, tag))
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Invalid CSV format: {e}")

    if not rows:
        raise HTTPException(status_code=400, detail="CSV file is empty or invalid")

    with sqlite3.connect(DB_FILE) as conn:
        c = conn.cursor()
        c.execute("DELETE FROM community_db")
        c.executemany("INSERT OR REPLACE INTO community_db (community, tag) VALUES (?, ?)", rows)
        conn.commit()

    return {"message": f"Loaded {len(rows)} community entries"}

@app.get("/get_community_tags")
def get_community_tags():
    with sqlite3.connect(DB_FILE) as conn:
        c = conn.cursor()
        c.execute("SELECT DISTINCT tag FROM community_db ORDER BY tag")
        tags = [row[0] for row in c.fetchall()]
    return {"tags": tags}

@app.post("/analyze_routes")
def analyze_routes(data: RoutesRequest):
    results = []
    with sqlite3.connect(DB_FILE) as conn:
        c = conn.cursor()
        for line in data.routes:
            parts = line.split()
            if not parts:
                continue
            prefix = parts[0]
            communities = parts[1:]
            decoded = []
            matched = False
            for comm in communities:
                # Exact match
                c.execute("SELECT tag FROM community_db WHERE community = ?", (comm,))
                row = c.fetchone()
                if row:
                    tag = row[0]
                    decoded.append({"community": comm, "tag": tag})
                    if not data.filter_tags or tag in data.filter_tags:
                        matched = True
                else:
                    # Try wildcard matching (e.g., "3356:*")
                    if ":" in comm:
                        asn, val = comm.split(":", 1)
                        c.execute("SELECT tag FROM community_db WHERE community = ?", (f"{asn}:*",))
                        row = c.fetchone()
                        if row:
                            tag = row[0]
                            decoded.append({"community": comm, "tag": tag})
                            if not data.filter_tags or tag in data.filter_tags:
                                matched = True
                        else:
                            decoded.append({"community": comm, "tag": "unknown"})
                    else:
                        decoded.append({"community": comm, "tag": "unknown"})
            if matched or not data.filter_tags:
                results.append({"prefix": prefix, "communities": decoded})
    return {"results": results}
