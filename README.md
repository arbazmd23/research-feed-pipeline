# Research Feed Pipeline

A scalable data ingestion pipeline for fetching, cleaning, and storing research articles from the **Crossref API**.  
The pipeline separates articles into two categories: those **with abstracts** and those **without abstracts**.  
It supports **MongoDB storage**, **JSONL backups**, and is designed with **batch processing and scalability** in mind.

## 🚀 Features
- Fetches research articles from the Crossref API (supports date range & pagination).
- Cleans and validates article metadata (DOI, title, authors, abstract, publication date).
- Separates and stores results in:
  - MongoDB (two databases: `with_abstracts` and `without_abstracts`)
  - JSONL backup files for portability.
- Handles **upserts** (insert/update by DOI).
- Configurable batch sizes and date ranges.
- Extensible for large-scale processing (1M+ records).

## 📦 Requirements
- Python 3.9+
- MongoDB running locally or remotely
- Crossref API (no auth key required, but you must provide your **email** for polite usage)

## 🔧 Installation
Clone the repository:
```bash
git remote add origin https://github.com/arbazmd23/research-feed-pipeline.git
cd research-feed-pipeline
```

Create and activate a virtual environment:

```bash
python -m venv .venv
source .venv/bin/activate   # Linux / macOS
.venv\Scripts\activate      # Windows
```

Install dependencies:

```bash
pip install -r requirements.txt
```

## ⚙️ Configuration

Edit the `FETCH_CONFIG` dictionary inside `main.py`:

```python
FETCH_CONFIG = {
    "from_date": "2024-12",        # Start date (YYYY, YYYY-MM, or YYYY-MM-DD)
    "to_date": "2025-12",          # End date
    "target_with_abstract": 500,   # Number of articles with abstracts
    "target_without_abstract": 500,# Number of articles without abstracts
    "batch_size": 100,             # API batch size
    "output_file_with_abstract": "articles_with_abstract.jsonl",
    "output_file_without_abstract": "articles_without_abstract.jsonl",
    "save_to_mongo": True,
    "save_to_jsonl": True
}
```

Also update `USER_AGENT` with your contact email for Crossref API compliance.

## ▶️ Usage

Run the pipeline:

```bash
python main.py
```

Example output:

```
Research Feed Bot Starting...
Fetching articles with filter: from-pub-date:2024-12-01,until-pub-date:2025-12-01,type:journal-article
Batch: +85 WITH abstract, +15 WITHOUT abstract
...
Successfully processed articles!
Database 1 (research_feed_with_abstracts): 500 articles WITH abstracts
Database 2 (research_feed_without_abstracts): 500 articles WITHOUT abstracts
```

## 📂 Outputs

* **MongoDB collections**:

  * `research_feed_with_abstracts.articles`
  * `research_feed_without_abstracts.articles`
* **JSONL files**:

  * `articles_with_abstract.jsonl`
  * `articles_without_abstract.jsonl`

## 🔮 Scalability Roadmap

This baseline can scale to **millions of records** by adding:

* DOI-based **de-duplication**.
* **Batch/distributed processing** (e.g., AWS Lambda, Kafka).
* **Incremental updates** (daily/weekly fetch).
* Migration to **AWS DynamoDB** with indexes for fast queries.

## 📜 License

MIT License
