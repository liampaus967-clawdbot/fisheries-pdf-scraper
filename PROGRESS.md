# WI DNR Fisheries Data Scraper - Progress Report

**Date:** 2026-02-10

## Current Status

### Data Downloaded
- **131 PDFs** from Wisconsin DNR fisheries reports
- **103 lake surveys** (comprehensive/fishery surveys)
- **28 river/stream surveys**

### Data Extracted
- **131 JSON files** in `data/processed/`
- **53 files** have species/stocking/catch data
- **78 files** need LLM re-extraction (API key required)

### Database
- **326 rows** in `fisheries.surveys` table
- **52 unique waterbodies**
- **13 species** tracked
- Connection: `river-router-db.c6xmmyu04pdo.us-east-1.rds.amazonaws.com`

## Files Structure

```
fisheries-pdf-scraper/
├── data/
│   ├── raw/           # 131 PDF files from WI DNR
│   └── processed/     # 131 JSON extraction results
├── src/
│   ├── scraper.py     # PDF extraction (camelot/tabula/LLM)
│   ├── download.py    # Batch download utility
│   └── load_to_db.py  # Database loader
├── LAKES_SUMMARY.txt  # Summary of extracted lakes
└── PROGRESS.md        # This file
```

## Data Sources

### Wisconsin DNR
- **URL:** https://dnr.wisconsin.gov/topic/Fishing/reports
- **Total available:** 357 PDFs
- **Downloaded:** 131 (all comprehensive + river surveys)
- **Remaining:** ~226 (spring shocking, creel, species-specific)

### Data Types Downloaded
| Type | Count | Status |
|------|-------|--------|
| Comprehensive surveys | 103 | ✅ Downloaded |
| River/stream surveys | 28 | ✅ Downloaded |
| Spring shocking | 52 | ❌ Not downloaded |
| Creel surveys | 7 | ❌ Not downloaded |
| Species assessments | 28 | ❌ Not downloaded |

## Known Issues

### LLM Extraction
- The `anthropic` package is now installed
- **Missing:** API key configuration in scraper
- 78 files processed with camelot/tabula have no species data
- Need to re-run with `--use-llm` flag after configuring API key

### Data Quality
- Some files have no species data (PDF format issues)
- County field often missing (parsed from filename)
- Waterbody names sometimes need cleanup

## Next Steps

1. **Configure API key** for LLM extraction
2. **Re-run extraction** on 78 files missing species data
3. **Download remaining** spring shocking surveys (52 more)
4. **Expand to other states** (MN has LakeFinder API)

## Database Schema

```sql
-- Main survey table
fisheries.surveys (
  id, source_id, country, state_province, county,
  waterbody_name, waterbody_type, state_waterbody_id,
  survey_year, survey_type, species_id, species_original,
  count, length_mm, cpue, effort_units, raw_data
)

-- Species lookup
fisheries.species (
  id, common_name, scientific_name, is_gamefish, is_invasive
)

-- Data sources
fisheries.data_sources (
  id, name, state_province, url
)
```

## Rivers Covered

- Mississippi River (Pools 5, 9, 10)
- Wisconsin River
- St. Croix River
- Namekagon River
- Fox River (Kenosha)
- Rock River & Sugar River
- Black River
- Brule River Flowage
- Red Cedar River
- Various creeks (Hay, Vance, Turtle, Lousy, Nye, Rush)

## Commands Reference

```bash
# Process single PDF with LLM
python src/scraper.py data/raw/file.pdf --use-llm -o data/processed/file.json

# Load all processed data to DB
python src/load_to_db.py

# Check database counts
PGPASSWORD=Pacific1ride psql -h river-router-db... -c "SELECT COUNT(*) FROM fisheries.surveys"
```
