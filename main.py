import requests
import json
import re
from datetime import datetime, timedelta
from pymongo import MongoClient

# --- Config ---
USER_AGENT = "ResearchFeedBot/1.0 (your_email@example.com)"  # replace with your email
MONGO_URI = "mongodb://localhost:27017/"
DB_NAME_WITH_ABSTRACT = "research_feed_with_abstracts"
DB_NAME_WITHOUT_ABSTRACT = "research_feed_without_abstracts"
COLLECTION_NAME = "articles"
CROSSREF_URL = "https://api.crossref.org/works"

# --- MongoDB Setup ---
def init_db():
    client = MongoClient(MONGO_URI)
    db_with_abstract = client[DB_NAME_WITH_ABSTRACT]
    db_without_abstract = client[DB_NAME_WITHOUT_ABSTRACT]
    return db_with_abstract[COLLECTION_NAME], db_without_abstract[COLLECTION_NAME]

# --- Clean Helpers ---
def clean_abstract(abstract):
    if not abstract:
        return ""
    abstract = re.sub(r"<.*?>", "", abstract)  # Remove HTML tags
    abstract = re.sub(r"\s+", " ", abstract)   # Normalize whitespace
    return abstract.strip()

def has_meaningful_abstract(abstract):
    """Check if abstract has meaningful content (not just empty or whitespace)"""
    if not abstract:
        return False
    cleaned = clean_abstract(abstract)
    return len(cleaned.strip()) > 0

def format_date(date_parts):
    if not date_parts:
        return ""
    year = str(date_parts[0]) if len(date_parts) > 0 else ""
    month = str(date_parts[1]).zfill(2) if len(date_parts) > 1 else "01"
    day = str(date_parts[2]).zfill(2) if len(date_parts) > 2 else "01"
    return f"{year}-{month}-{day}" if year else ""

def parse_date_input(date_str):
    """Parse date string in various formats (YYYY, YYYY-MM, YYYY-MM-DD)"""
    if not date_str:
        return None
    
    try:
        # Try different date formats
        if len(date_str) == 4:  # YYYY
            return datetime.strptime(date_str, "%Y")
        elif len(date_str) == 7:  # YYYY-MM
            return datetime.strptime(date_str, "%Y-%m")
        elif len(date_str) == 10:  # YYYY-MM-DD
            return datetime.strptime(date_str, "%Y-%m-%d")
        else:
            raise ValueError("Invalid date format")
    except ValueError:
        raise ValueError(f"Date must be in format YYYY, YYYY-MM, or YYYY-MM-DD. Got: {date_str}")

def build_date_range(from_date, to_date):
    """Build date range for API filter"""
    if from_date and to_date:
        from_str = from_date.strftime("%Y-%m-%d")
        to_str = to_date.strftime("%Y-%m-%d")
        return f"from-pub-date:{from_str},until-pub-date:{to_str}"
    elif from_date:
        from_str = from_date.strftime("%Y-%m-%d")
        return f"from-pub-date:{from_str}"
    elif to_date:
        to_str = to_date.strftime("%Y-%m-%d")
        return f"until-pub-date:{to_str}"
    else:
        # Default to current year if no dates provided
        current_year = datetime.now().year
        return f"from-pub-date:{current_year}-01-01,until-pub-date:{current_year}-12-31"

# --- Fetch from Crossref API ---
def fetch_articles(from_date=None, to_date=None, rows=100, target_with_abstract=500, target_without_abstract=500):
    """
    Fetch articles and separate them based on abstract availability
    
    Args:
        from_date: datetime object for start date
        to_date: datetime object for end date
        rows: number of results per API call
        target_with_abstract: target number of articles WITH abstracts
        target_without_abstract: target number of articles WITHOUT abstracts
    """
    articles_with_abstract = []
    articles_without_abstract = []
    cursor = None
    total_processed = 0

    # Build date filter
    date_filter = build_date_range(from_date, to_date)
    
    # Build complete filter
    filters = [date_filter, "type:journal-article"]
    filter_string = ",".join(filters)
    print(f"Fetching articles with filter: {filter_string}")
    print(f"Target: {target_with_abstract} WITH abstracts, {target_without_abstract} WITHOUT abstracts")

    while (len(articles_with_abstract) < target_with_abstract or 
           len(articles_without_abstract) < target_without_abstract):
        
        params = {
            "filter": filter_string,
            "rows": rows,
            "cursor": cursor or "*",
            "mailto": "your_email@example.com"
        }
        headers = {"User-Agent": USER_AGENT}
        
        try:
            resp = requests.get(CROSSREF_URL, params=params, headers=headers)
            resp.raise_for_status()
            data = resp.json()
        except requests.RequestException as e:
            print(f"API request failed: {e}")
            break

        items = data.get("message", {}).get("items", [])
        if not items:
            print("No more articles found")
            break

        batch_with_abstract = 0
        batch_without_abstract = 0
        
        for item in items:
            total_processed += 1
            
            # --- Extract fields ---
            doi = item.get("DOI", "").strip()
            title = " ".join(item.get("title", [])).strip()
            raw_abstract = item.get("abstract", "")
            abstract = clean_abstract(raw_abstract)
            
            authors = []
            for a in item.get("author", []):
                name_parts = [a.get("given", ""), a.get("family", "")]
                authors.append(" ".join(p for p in name_parts if p))
            authors_str = ", ".join(authors)

            date_parts = item.get("issued", {}).get("date-parts", [[]])[0]
            published_date = format_date(date_parts)
            journal = item.get("container-title", [""])[0] if item.get("container-title") else ""

            # --- Validation: store only if essential fields are present ---
            if not (doi and title and published_date):
                continue  

            article = {
                "doi": doi,
                "title": title,
                "abstract": abstract,
                "authors": authors_str,
                "published_date": published_date,
                "journal": journal,
                "fetched_at": datetime.now().isoformat()
            }
            
            # --- SEPARATE BY ABSTRACT AVAILABILITY ---
            if has_meaningful_abstract(abstract):
                if len(articles_with_abstract) < target_with_abstract:
                    articles_with_abstract.append(article)
                    batch_with_abstract += 1
            else:
                if len(articles_without_abstract) < target_without_abstract:
                    articles_without_abstract.append(article)
                    batch_without_abstract += 1

        print(f"Batch: +{batch_with_abstract} WITH abstract, +{batch_without_abstract} WITHOUT abstract")
        print(f"Total: {len(articles_with_abstract)}/{target_with_abstract} WITH, {len(articles_without_abstract)}/{target_without_abstract} WITHOUT")

        cursor = data.get("message", {}).get("next-cursor")
        if not cursor:
            print("Reached end of results")
            break

    print(f"Processing complete. Processed {total_processed} total articles")
    print("- " * 20)
    return articles_with_abstract, articles_without_abstract

# --- Save to MongoDB (Insert or Update) ---
def save_to_mongo(collection, articles, db_name):
    if not articles:
        return
    
    print(f"Saving {len(articles)} articles to MongoDB ({db_name})...")
    updated_count = 0
    inserted_count = 0
    
    for a in articles:
        result = collection.update_one(
            {"doi": a["doi"]}, 
            {"$set": a}, 
            upsert=True
        )
        if result.upserted_id:
            inserted_count += 1
        elif result.modified_count > 0:
            updated_count += 1
    
    print(f"MongoDB ({db_name}): {inserted_count} inserted, {updated_count} updated")

# --- Save to JSONL ---
def save_to_jsonl(articles, filename):
    if not articles:
        print(f"No articles to save to {filename}")
        return
    
    print(f"Saving {len(articles)} articles to JSONL: {filename}")
    
    with open(filename, "w", encoding="utf-8") as f:
        for a in articles:
            f.write(json.dumps(a, ensure_ascii=False) + "\n")
    
    print(f"JSONL saved: {filename}")

# --- Hardcoded Configuration ---
# CHANGE THESE SETTINGS AS NEEDED
FETCH_CONFIG = {
    "from_date": "2024-12",           # This input feild also accept data in this format YYYY, YYYY-MM, or YYYY-MM-DD
    "to_date": "2025-12",                  # Optional end date YYYY, YYYY-MM, or YYYY-MM-DD
    "target_with_abstract": 500,      # Target articles WITH abstracts
    "target_without_abstract": 500,   # Target articles WITHOUT abstracts
    "batch_size": 100,                # Articles per API call for batch processing
    "output_file_with_abstract": "articles_with_abstract.jsonl", # Output file for articles WITH abstracts
    "output_file_without_abstract": "articles_without_abstract.jsonl", # Output file for articles WITHOUT abstracts
    "save_to_mongo": True,            # Set to False to skip MongoDB
    "save_to_jsonl": True             # Always True - will always save JSONL
}

def main():
    from_date = None
    to_date = None
    
    try:
        if FETCH_CONFIG["from_date"]:
            from_date = parse_date_input(FETCH_CONFIG["from_date"])
        if FETCH_CONFIG["to_date"]:
            to_date = parse_date_input(FETCH_CONFIG["to_date"])
    except ValueError as e:
        print(f" Date parsing error: {e}")
        print(" Check FETCH_CONFIG['from_date'] and FETCH_CONFIG['to_date'] format")
        return

    if from_date and to_date and from_date > to_date:
        print(" Error: from_date cannot be after to_date")
        return

    print("Research Feed Bot Starting...")
    print(f"Date range: {from_date.strftime('%Y-%m-%d') if from_date else 'None'} to {to_date.strftime('%Y-%m-%d') if to_date else 'None'}")
    print(f"Target: {FETCH_CONFIG['target_with_abstract']} WITH abstracts, {FETCH_CONFIG['target_without_abstract']} WITHOUT abstracts")
    print("- " * 20)
    
    # Fetch articles and separate by abstract availability
    articles_with_abstract, articles_without_abstract = fetch_articles(
        from_date=from_date,
        to_date=to_date,
        rows=FETCH_CONFIG["batch_size"],
        target_with_abstract=FETCH_CONFIG["target_with_abstract"],
        target_without_abstract=FETCH_CONFIG["target_without_abstract"]
    )

    print(f"\n FINAL RESULTS:")
    print(f" Articles WITH abstracts: {len(articles_with_abstract)}")
    print(f" Articles WITHOUT abstracts: {len(articles_without_abstract)}")
    print("- " * 20)
    # Initialize MongoDB collections
    if FETCH_CONFIG["save_to_mongo"]:
        try:
            collection_with_abstract, collection_without_abstract = init_db()
            
            # Save articles with abstracts
            if articles_with_abstract:
                save_to_mongo(collection_with_abstract, articles_with_abstract, DB_NAME_WITH_ABSTRACT)
            
            # Save articles without abstracts
            if articles_without_abstract:
                save_to_mongo(collection_without_abstract, articles_without_abstract, DB_NAME_WITHOUT_ABSTRACT)
                
        except Exception as e:
            print(f" MongoDB save failed: {e}")
            print(" Set FETCH_CONFIG['save_to_mongo'] = False to skip MongoDB")

    # Save to separate JSONL files
    if FETCH_CONFIG["save_to_jsonl"]:
        save_to_jsonl(articles_with_abstract, FETCH_CONFIG["output_file_with_abstract"])
        save_to_jsonl(articles_without_abstract, FETCH_CONFIG["output_file_without_abstract"])

    print(f"\n Successfully processed articles!")
    print(f" Database 1 ({DB_NAME_WITH_ABSTRACT}): {len(articles_with_abstract)} articles WITH abstracts")
    print(f" Database 2 ({DB_NAME_WITHOUT_ABSTRACT}): {len(articles_without_abstract)} articles WITHOUT abstracts")
    
    # Show some stats
    all_articles = articles_with_abstract + articles_without_abstract
    if all_articles:
        dates = [a['published_date'] for a in all_articles if a['published_date']]
        if dates:
            print(f" Date range in results: {min(dates)} to {max(dates)}")

# --- Main ---
if __name__ == "__main__":
    main()