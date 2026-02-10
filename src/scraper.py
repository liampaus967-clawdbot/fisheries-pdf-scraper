#!/usr/bin/env python3
"""
Fisheries PDF Scraper - Main extraction module

Extracts fish survey data from state DNR PDF reports using:
1. Camelot (for tables with borders)
2. Tabula (for borderless tables)
3. pdfplumber (for complex layouts)
4. Claude API (fallback for difficult PDFs)
"""

import click
import pandas as pd
from pathlib import Path
from typing import Optional, List, Dict, Any
import json
import yaml
import logging

# PDF parsing libraries
try:
    import camelot
    CAMELOT_AVAILABLE = True
except ImportError:
    CAMELOT_AVAILABLE = False

try:
    import tabula
    TABULA_AVAILABLE = True
except ImportError:
    TABULA_AVAILABLE = False

try:
    import pdfplumber
    PDFPLUMBER_AVAILABLE = True
except ImportError:
    PDFPLUMBER_AVAILABLE = False

# LLM (optional)
try:
    import anthropic
    ANTHROPIC_AVAILABLE = True
except ImportError:
    ANTHROPIC_AVAILABLE = False

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


class FisheriesPDFScraper:
    """Extract fish survey data from PDF reports."""
    
    def __init__(self, config_path: Optional[str] = None, use_llm: bool = False):
        self.config = self._load_config(config_path)
        self.use_llm = use_llm
        
        if use_llm and ANTHROPIC_AVAILABLE:
            import os
            api_key = os.environ.get('ANTHROPIC_API_KEY') or self.config.get('anthropic_api_key')
            if api_key:
                self.claude = anthropic.Anthropic(api_key=api_key)
            else:
                logger.warning("ANTHROPIC_API_KEY not set, LLM extraction disabled")
                self.use_llm = False
    
    def _load_config(self, config_path: Optional[str]) -> dict:
        """Load configuration from YAML file."""
        if config_path and Path(config_path).exists():
            with open(config_path) as f:
                return yaml.safe_load(f)
        return {}
    
    def extract_tables_camelot(self, pdf_path: str) -> List[pd.DataFrame]:
        """Extract tables using Camelot (best for bordered tables)."""
        if not CAMELOT_AVAILABLE:
            logger.warning("Camelot not available")
            return []
        
        try:
            # Try lattice mode first (bordered tables)
            tables = camelot.read_pdf(pdf_path, flavor='lattice', pages='all')
            if len(tables) > 0:
                logger.info(f"Camelot (lattice) found {len(tables)} tables")
                return [t.df for t in tables]
            
            # Fall back to stream mode (borderless tables)
            tables = camelot.read_pdf(pdf_path, flavor='stream', pages='all')
            logger.info(f"Camelot (stream) found {len(tables)} tables")
            return [t.df for t in tables]
        except Exception as e:
            logger.error(f"Camelot extraction failed: {e}")
            return []
    
    def extract_tables_tabula(self, pdf_path: str) -> List[pd.DataFrame]:
        """Extract tables using Tabula."""
        if not TABULA_AVAILABLE:
            logger.warning("Tabula not available")
            return []
        
        try:
            tables = tabula.read_pdf(pdf_path, pages='all', multiple_tables=True)
            logger.info(f"Tabula found {len(tables)} tables")
            return tables
        except Exception as e:
            logger.error(f"Tabula extraction failed: {e}")
            return []
    
    def extract_text_pdfplumber(self, pdf_path: str) -> str:
        """Extract all text using pdfplumber."""
        if not PDFPLUMBER_AVAILABLE:
            logger.warning("pdfplumber not available")
            return ""
        
        try:
            text_parts = []
            with pdfplumber.open(pdf_path) as pdf:
                for page in pdf.pages:
                    text_parts.append(page.extract_text() or "")
            return "\n\n".join(text_parts)
        except Exception as e:
            logger.error(f"pdfplumber extraction failed: {e}")
            return ""
    
    def extract_with_llm(self, pdf_path: str, text: str) -> Dict[str, Any]:
        """Use Claude to extract structured data from PDF text."""
        if not self.use_llm or not hasattr(self, 'claude'):
            return {}
        
        prompt = f"""Extract fish survey data from this DNR report. Return JSON with this structure:
{{
    "waterbody_name": "lake or river name",
    "waterbody_type": "lake" or "river",
    "county": "county name",
    "state": "state abbreviation",
    "survey_date": "YYYY-MM-DD",
    "survey_type": "electrofishing, gill net, etc.",
    "species_data": [
        {{
            "species": "common name",
            "count": number caught,
            "avg_length_inches": average length,
            "min_length_inches": minimum,
            "max_length_inches": maximum,
            "avg_weight_lbs": average weight,
            "cpue": catch per unit effort
        }}
    ]
}}

PDF TEXT:
{text[:15000]}
"""
        
        try:
            response = self.claude.messages.create(
                model="claude-sonnet-4-20250514",
                max_tokens=4000,
                messages=[{"role": "user", "content": prompt}]
            )
            
            # Parse JSON from response
            content = response.content[0].text
            # Find JSON in response
            start = content.find('{')
            end = content.rfind('}') + 1
            if start >= 0 and end > start:
                return json.loads(content[start:end])
        except Exception as e:
            logger.error(f"LLM extraction failed: {e}")
        
        return {}
    
    def identify_fish_tables(self, tables: List[pd.DataFrame]) -> List[pd.DataFrame]:
        """Filter tables to those containing fish data."""
        fish_keywords = [
            'species', 'fish', 'length', 'weight', 'cpue', 'catch',
            'walleye', 'bass', 'pike', 'perch', 'bluegill', 'crappie',
            'musky', 'trout', 'salmon', 'catfish'
        ]
        
        fish_tables = []
        for df in tables:
            # Check if any cell contains fish-related keywords
            df_str = df.to_string().lower()
            if any(kw in df_str for kw in fish_keywords):
                fish_tables.append(df)
        
        return fish_tables
    
    def scrape(self, pdf_path: str) -> Dict[str, Any]:
        """Main scraping function - tries multiple methods."""
        pdf_path = str(pdf_path)
        logger.info(f"Scraping: {pdf_path}")
        
        result = {
            'source_file': pdf_path,
            'extraction_method': None,
            'tables': [],
            'structured_data': None,
            'raw_text': None
        }
        
        # Extract text first (needed for LLM)
        text = self.extract_text_pdfplumber(pdf_path)
        result['raw_text'] = text[:5000] if text else None
        
        # If LLM mode enabled, use it directly (best results)
        if self.use_llm and text:
            structured = self.extract_with_llm(pdf_path, text)
            if structured:
                result['extraction_method'] = 'llm'
                result['structured_data'] = structured
                return result
        
        # Fallback: Try Camelot
        tables = self.extract_tables_camelot(pdf_path)
        if tables:
            fish_tables = self.identify_fish_tables(tables)
            if fish_tables:
                result['extraction_method'] = 'camelot'
                result['tables'] = [df.to_dict() for df in fish_tables]
                return result
        
        # Fallback: Try Tabula
        tables = self.extract_tables_tabula(pdf_path)
        if tables:
            fish_tables = self.identify_fish_tables(tables)
            if fish_tables:
                result['extraction_method'] = 'tabula'
                result['tables'] = [df.to_dict() for df in fish_tables]
                return result
        
        result['extraction_method'] = 'text_only'
        return result


@click.command()
@click.argument('pdf_path', type=click.Path(exists=True))
@click.option('--config', '-c', type=click.Path(), help='Config file path')
@click.option('--use-llm', is_flag=True, help='Use Claude API for difficult PDFs')
@click.option('--output', '-o', type=click.Path(), help='Output JSON file')
def main(pdf_path: str, config: Optional[str], use_llm: bool, output: Optional[str]):
    """Extract fish survey data from a PDF report."""
    scraper = FisheriesPDFScraper(config_path=config, use_llm=use_llm)
    result = scraper.scrape(pdf_path)
    
    if output:
        with open(output, 'w') as f:
            json.dump(result, f, indent=2, default=str)
        logger.info(f"Results saved to {output}")
    else:
        print(json.dumps(result, indent=2, default=str))


if __name__ == '__main__':
    main()
