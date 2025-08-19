import requests
import sqlite3
import json
import re
from datetime import datetime

# --- Config ---
USER_AGENT = "ResearchFeedBot/1.0 (your_email@example.com)"
DB_FILE = "articles_1.db"
JSONL_FILE = "articles_1.jsonl"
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

# --- Clean Helpers ---
def clean_abstract(abstract):
    if not abstract:
        return ""
    abstract = re.sub(r"<.*?>", "", abstract)        # Remove HTML tags
    abstract = re.sub(r"\s+", " ", abstract)         # Remove extra spaces/newlines
    return abstract.strip()

def format_date(date_parts):
    if not date_parts:
        return ""
    parts = date_parts  # e.g., [2025, 7, 14]
    year = str(parts[0]) if len(parts) > 0 else ""
    month = str(parts[1]).zfill(2) if len(parts) > 1 else "01"
    day = str(parts[2]).zfill(2) if len(parts) > 2 else "01"
    return f"{year}-{month}-{day}" if year else ""

# --- Fetch from Crossref API ---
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
            if not item.get("abstract"):  # skip if no abstract
                continue

            doi = item.get("DOI", "").strip()
            title = " ".join(item.get("title", [])).strip()
            abstract = clean_abstract(item.get("abstract", ""))
            authors = []
            for a in item.get("author", []):
                name_parts = [a.get("given", ""), a.get("family", "")]
                authors.append(" ".join(p for p in name_parts if p))
            authors_str = ", ".join(authors)

            date_parts = item.get("issued", {}).get("date-parts", [[]])[0]
            published_date = format_date(date_parts)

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

# --- Save to DB (Insert or Update) ---
def save_to_db(conn, articles):
    cur = conn.cursor()
    for a in articles:
        try:
            cur.execute("""
                INSERT INTO articles (doi, title, abstract, authors, published_date)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(doi) DO UPDATE SET
                    title=excluded.title,
                    abstract=excluded.abstract,
                    authors=excluded.authors,
                    published_date=excluded.published_date
            """, (a["doi"], a["title"], a["abstract"], a["authors"], a["published_date"]))
        except sqlite3.Error as e:
            print(f"DB insert/update error for {a['doi']}: {e}")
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
