# Fisheries PDF Scraper

Extracts fish survey data from state DNR PDF reports and loads it into a PostgreSQL database.

## Features

- Multi-state support (WI, MN, MI, NY, PA, etc.)
- Traditional PDF parsing (Camelot, Tabula, pdfplumber)
- Optional LLM-assisted extraction for complex PDFs
- Automatic species normalization (ITIS)
- NHD waterbody geocoding
- HUC watershed assignment

## Installation

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Usage

```bash
# Scrape a single PDF
python src/scraper.py data/raw/WI_LakeMendota_2024.pdf

# Batch process a state
python src/batch.py --state WI --year 2024

# With LLM fallback (requires ANTHROPIC_API_KEY)
python src/scraper.py data/raw/complex_report.pdf --use-llm
```

## Configuration

Copy `config/config.example.yaml` to `config/config.yaml` and set:
- Database connection
- State-specific parsing rules
- Optional: Anthropic API key for LLM extraction

## Supported States

| State | Status | Notes |
|-------|--------|-------|
| Wisconsin | 🟡 In Progress | PDF surveys by county |
| Minnesota | 🔴 Planned | LakeFinder PDFs |
| Michigan | 🔴 Planned | Status reports |

## Architecture

```
PDF → Parser → Normalizer → Geocoder → Database
         ↓
    (LLM fallback)
```
