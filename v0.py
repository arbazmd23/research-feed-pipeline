import requests
import sqlite3
import json
from datetime import datetime

# --- Config ---
USER_AGENT = "ResearchFeedBot/1.0 (your_email@example.com)"
DB_FILE = "articles.db"
JSONL_FILE = "articles.jsonl"
CROSSREF_URL = "https://api.crossref.org/works"

# --- DB Setup ---
def init_db():
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS articles (
            doi TEXT PRIMARY KEY,
            title TEXT,
            abstract TEXT,
            authors TEXT,
            published_date TEXT
        )
    """)
    conn.commit()
    return conn

# --- Fetch from Crossref ---
def fetch_articles(year=2025, rows=100, max_results=500):
    all_articles = []
    cursor = None

    while len(all_articles) < max_results:
        params = {
            "filter": f"from-pub-date:{year}-01-01,until-pub-date:{year}-12-31,type:journal-article",
            "rows": rows,
            "cursor": cursor or "*",
            "mailto": "your_email@example.com"
        }
        headers = {"User-Agent": USER_AGENT}
        resp = requests.get(CROSSREF_URL, params=params, headers=headers)
        resp.raise_for_status()
        data = resp.json()

        items = data.get("message", {}).get("items", [])
        for item in items:
            doi = item.get("DOI", "").strip()
            title = " ".join(item.get("title", [])).strip()
            abstract = item.get("abstract", "").strip()
            authors = []
            for a in item.get("author", []):
                name_parts = [a.get("given", ""), a.get("family", "")]
                authors.append(" ".join(p for p in name_parts if p))
            authors_str = ", ".join(authors)
            date_parts = item.get("issued", {}).get("date-parts", [[]])[0]
            published_date = "-".join(str(p) for p in date_parts).strip() if date_parts else ""

            all_articles.append({
                "doi": doi,
                "title": title,
                "abstract": abstract,
                "authors": authors_str,
                "published_date": published_date
            })

        cursor = data.get("message", {}).get("next-cursor")
        if not cursor:
            break

    # Deduplicate by DOI
    unique_articles = {a["doi"]: a for a in all_articles if a["doi"]}.values()
    return list(unique_articles)[:max_results]

# --- Save to DB ---
def save_to_db(conn, articles):
    cur = conn.cursor()
    for a in articles:
        try:
            cur.execute("""
                INSERT OR IGNORE INTO articles (doi, title, abstract, authors, published_date)
                VALUES (?, ?, ?, ?, ?)
            """, (a["doi"], a["title"], a["abstract"], a["authors"], a["published_date"]))
        except sqlite3.Error as e:
            print(f"DB insert error for {a['doi']}: {e}")
    conn.commit()

# --- Save to JSONL ---
def save_to_jsonl(articles):
    with open(JSONL_FILE, "w", encoding="utf-8") as f:
        for a in articles:
            f.write(json.dumps(a, ensure_ascii=False) + "\n")

# --- Main ---
if __name__ == "__main__":
    conn = init_db()
    articles = fetch_articles()
    save_to_db(conn, articles)
    save_to_jsonl(articles)
    conn.close()
    print(f"Saved {len(articles)} articles to {DB_FILE} and {JSONL_FILE}")
