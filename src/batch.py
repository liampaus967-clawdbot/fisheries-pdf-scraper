#!/usr/bin/env python3
"""
Batch process PDFs for a state/year combination.
Downloads PDFs from state DNR websites and extracts data.
"""

import click
import requests
from pathlib import Path
from typing import List
import logging
from tqdm import tqdm
from scraper import FisheriesPDFScraper
import json
import yaml

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# Wisconsin DNR report listing (example)
WI_COUNTIES = [
    "Adams", "Ashland", "Barron", "Bayfield", "Brown", "Buffalo", "Burnett",
    "Calumet", "Chippewa", "Clark", "Columbia", "Crawford", "Dane", "Dodge",
    "Door", "Douglas", "Dunn", "EauClaire", "Florence", "FondduLac", "Forest",
    "Grant", "Green", "GreenLake", "Iowa", "Iron", "Jackson", "Jefferson",
    "Juneau", "Kenosha", "Kewaunee", "LaCrosse", "Lafayette", "Langlade",
    "Lincoln", "Manitowoc", "Marathon", "Marinette", "Marquette", "Monroe",
    "Oconto", "Oneida", "Outagamie", "Pepin", "Pierce", "Polk", "Portage",
    "Price", "Racine", "Richland", "Rock", "Rusk", "StCroix", "Sauk",
    "Sawyer", "Shawano", "Sheboygan", "Taylor", "Trempealeau", "Vernon",
    "Vilas", "Walworth", "Washburn", "Washington", "Waukesha", "Waupaca",
    "Waushara", "Winnebago", "Wood"
]


def download_pdf(url: str, output_path: Path) -> bool:
    """Download a PDF file."""
    try:
        resp = requests.get(url, timeout=30)
        if resp.status_code == 200 and 'pdf' in resp.headers.get('content-type', '').lower():
            output_path.parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, 'wb') as f:
                f.write(resp.content)
            return True
    except Exception as e:
        logger.error(f"Failed to download {url}: {e}")
    return False


def discover_wi_pdfs(county: str) -> List[str]:
    """
    Discover PDF URLs for a Wisconsin county.
    Note: This is a simplified example. Real implementation would 
    scrape the DNR website for current report links.
    """
    base_url = "https://dnr.wisconsin.gov/sites/default/files/topic/Fishing"
    # Example pattern - actual URLs vary
    return [
        f"{base_url}/Reports_{county}*.pdf"
    ]


@click.command()
@click.option('--state', '-s', required=True, help='State code (WI, MN, etc.)')
@click.option('--county', '-c', help='Specific county (optional)')
@click.option('--year', '-y', type=int, help='Filter by year')
@click.option('--config', type=click.Path(), help='Config file')
@click.option('--use-llm', is_flag=True, help='Use LLM for extraction')
@click.option('--output-dir', '-o', default='data/processed', help='Output directory')
def main(state: str, county: str, year: int, config: str, use_llm: bool, output_dir: str):
    """Batch process fisheries PDFs for a state."""
    
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    
    scraper = FisheriesPDFScraper(config_path=config, use_llm=use_llm)
    
    # Find all PDFs in raw data directory
    raw_dir = Path('data/raw')
    if not raw_dir.exists():
        logger.error(f"Raw data directory not found: {raw_dir}")
        logger.info("Download PDFs first, or provide a directory with --input-dir")
        return
    
    # Filter by state
    pdf_files = list(raw_dir.glob(f"{state}*.pdf"))
    if county:
        pdf_files = [p for p in pdf_files if county.lower() in p.name.lower()]
    
    if not pdf_files:
        logger.warning(f"No PDFs found for state={state}")
        return
    
    logger.info(f"Processing {len(pdf_files)} PDFs...")
    
    results = []
    for pdf_path in tqdm(pdf_files, desc="Processing"):
        result = scraper.scrape(str(pdf_path))
        results.append(result)
        
        # Save individual result
        out_file = output_path / f"{pdf_path.stem}.json"
        with open(out_file, 'w') as f:
            json.dump(result, f, indent=2, default=str)
    
    # Save combined results
    combined_file = output_path / f"{state}_combined.json"
    with open(combined_file, 'w') as f:
        json.dump(results, f, indent=2, default=str)
    
    logger.info(f"Results saved to {output_path}")
    
    # Summary
    methods = {}
    for r in results:
        m = r.get('extraction_method', 'failed')
        methods[m] = methods.get(m, 0) + 1
    
    logger.info("Extraction summary:")
    for method, count in methods.items():
        logger.info(f"  {method}: {count}")


if __name__ == '__main__':
    main()
