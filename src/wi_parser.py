#!/usr/bin/env python3
"""
Wisconsin DNR PDF Parser

Specialized parser for Wisconsin DNR fisheries survey reports.
Extracts stocking data, catch rates, and species statistics.
"""

import pdfplumber
import re
import json
from pathlib import Path
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, asdict
from datetime import datetime


@dataclass
class StockingRecord:
    year: int
    species: str
    size_class: str  # "small fingerling", "large fingerling", etc.
    count: int
    avg_length_inches: float


@dataclass 
class CatchRate:
    species: str
    rate: float
    unit: str  # "fish/acre", "fish/net-night", "fish/mile"
    survey_type: Optional[str] = None
    percentile: Optional[str] = None  # "above 75th", etc.


@dataclass
class WisconsinSurveyReport:
    waterbody_name: str
    waterbody_code: str
    county: str
    state: str = "WI"
    survey_year: int = None
    survey_type: str = "comprehensive"
    
    # Extracted data
    stocking_records: List[StockingRecord] = None
    catch_rates: List[CatchRate] = None
    species_present: List[str] = None
    
    # Metadata
    source_file: str = None
    extracted_at: str = None


class WisconsinDNRParser:
    """Parse Wisconsin DNR fisheries survey PDFs."""
    
    # Common species in WI surveys
    SPECIES_PATTERNS = {
        'walleye': r'walleye',
        'northern_pike': r'northern pike',
        'muskellunge': r'musk(?:ellunge|ie|y)',
        'smallmouth_bass': r'smallmouth bass',
        'largemouth_bass': r'largemouth bass',
        'bluegill': r'bluegill',
        'black_crappie': r'black crappie',
        'white_crappie': r'white crappie',
        'yellow_perch': r'yellow perch',
        'rock_bass': r'rock bass',
        'channel_catfish': r'channel catfish',
        'lake_sturgeon': r'lake sturgeon',
        'brook_trout': r'brook trout',
        'brown_trout': r'brown trout',
        'rainbow_trout': r'rainbow trout',
    }
    
    def __init__(self):
        self.text = ""
        self.report = None
    
    def parse(self, pdf_path: str) -> WisconsinSurveyReport:
        """Parse a Wisconsin DNR survey PDF."""
        pdf_path = Path(pdf_path)
        
        # Extract text
        with pdfplumber.open(pdf_path) as pdf:
            self.text = "\n".join(page.extract_text() or "" for page in pdf.pages)
        
        # Initialize report
        self.report = WisconsinSurveyReport(
            waterbody_name="",
            waterbody_code="",
            county="",
            source_file=str(pdf_path),
            extracted_at=datetime.utcnow().isoformat(),
            stocking_records=[],
            catch_rates=[],
            species_present=[]
        )
        
        # Extract metadata
        self._extract_metadata()
        
        # Extract stocking records
        self._extract_stocking()
        
        # Extract catch rates
        self._extract_catch_rates()
        
        # Find species present
        self._extract_species()
        
        return self.report
    
    def _extract_metadata(self):
        """Extract lake name, county, waterbody code."""
        # Pattern: "Survey Report for\nLake Name, County County, WI"
        name_match = re.search(
            r'Survey Report for\s+([^,\n]+),\s+(\w+)\s+County',
            self.text, re.IGNORECASE
        )
        if name_match:
            self.report.waterbody_name = name_match.group(1).strip()
            self.report.county = name_match.group(2).strip()
        
        # Waterbody code
        code_match = re.search(r'Waterbody Code\s+(\d+)', self.text)
        if code_match:
            self.report.waterbody_code = code_match.group(1)
        
        # Survey year (from title or date)
        year_match = re.search(r'(\d{4})\s+Comprehensive', self.text)
        if year_match:
            self.report.survey_year = int(year_match.group(1))
    
    def _extract_stocking(self):
        """Extract fish stocking records from Appendix Table 1."""
        # Find stocking section
        stocking_section = self.text
        if "Appendix Table 1" in self.text:
            start = self.text.find("Appendix Table 1")
            end = self.text.find("Appendix Table 2", start)
            if end > start:
                stocking_section = self.text[start:end]
        
        # Pattern: Year Species Size-class Count Avg-length
        # Example: 2022 WALLEYE LARGE FINGERLING 7,335 6.9
        pattern = r'(\d{4})\s+(WALLEYE|MUSKELLUNGE|NORTHERN PIKE|LARGEMOUTH BASS|SMALLMOUTH BASS|BROOK TROUT|BROWN TROUT|RAINBOW TROUT)\s+(SMALL FINGERLING|LARGE FINGERLING|FINGERLING|FRY|YEARLING|ADULT)\s+([\d,]+)\s+([\d.]+)'
        
        for match in re.finditer(pattern, stocking_section, re.IGNORECASE):
            year, species, size_class, count, length = match.groups()
            self.report.stocking_records.append(StockingRecord(
                year=int(year),
                species=species.title(),
                size_class=size_class.lower(),
                count=int(count.replace(',', '')),
                avg_length_inches=float(length)
            ))
    
    def _extract_catch_rates(self):
        """Extract catch rates from the report."""
        # Patterns for different catch rate formats
        patterns = [
            # "X.X fish/acre"
            (r'([\d.]+)\s*fish/acre', 'fish/acre'),
            # "X.X fish/net-night"
            (r'([\d.]+)\s*fish/net-night', 'fish/net-night'),
            # "X.X fish/mile"
            (r'([\d.]+)\s*fish/mile', 'fish/mile'),
        ]
        
        # Look for species-specific catch rates
        for species_key, species_pattern in self.SPECIES_PATTERNS.items():
            for line in self.text.split('\n'):
                line_lower = line.lower()
                if re.search(species_pattern, line_lower):
                    for pattern, unit in patterns:
                        match = re.search(pattern, line_lower)
                        if match:
                            rate = float(match.group(1))
                            # Check for percentile mention
                            percentile = None
                            if 'percentile' in line_lower:
                                pct_match = re.search(r'(\d+)(?:th|st|nd|rd)\s*percentile', line_lower)
                                if pct_match:
                                    percentile = f"{pct_match.group(1)}th percentile"
                            
                            self.report.catch_rates.append(CatchRate(
                                species=species_key.replace('_', ' ').title(),
                                rate=rate,
                                unit=unit,
                                percentile=percentile
                            ))
                            break
    
    def _extract_species(self):
        """Find all species mentioned in the report."""
        for species_key, pattern in self.SPECIES_PATTERNS.items():
            if re.search(pattern, self.text, re.IGNORECASE):
                species_name = species_key.replace('_', ' ').title()
                if species_name not in self.report.species_present:
                    self.report.species_present.append(species_name)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert report to dictionary."""
        data = asdict(self.report)
        # Convert dataclass lists to dicts
        data['stocking_records'] = [asdict(r) for r in self.report.stocking_records]
        data['catch_rates'] = [asdict(r) for r in self.report.catch_rates]
        return data
    
    def to_json(self) -> str:
        """Convert report to JSON string."""
        return json.dumps(self.to_dict(), indent=2)


if __name__ == '__main__':
    import sys
    
    if len(sys.argv) < 2:
        print("Usage: python wi_parser.py <pdf_path>")
        sys.exit(1)
    
    parser = WisconsinDNRParser()
    report = parser.parse(sys.argv[1])
    print(parser.to_json())
