#!/usr/bin/env python3
"""
Wisconsin DNR PDF Parser

Specialized parser for Wisconsin DNR fisheries survey reports.
Extracts stocking data, catch rates, and species statistics.

Handles multiple title formats:
1. "Survey Report for Lake Name, County County, WI"
2. "Survey Report for Lake Name\nCounty County, Wisconsin"
3. "LAKE: NAME COUNTY: COUNTY YEAR: YYYY" (Information Sheet)
4. "Fishery Survey - Lake Name,\nCounty County, YYYY"
"""

import pdfplumber
import re
import json
from pathlib import Path
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, asdict
from datetime import datetime, timezone


@dataclass
class StockingRecord:
    year: int
    species: str
    size_class: str
    count: int
    avg_length_inches: float


@dataclass 
class CatchRate:
    species: str
    rate: float
    unit: str
    survey_type: Optional[str] = None
    percentile: Optional[str] = None


@dataclass
class WisconsinSurveyReport:
    waterbody_name: str
    waterbody_code: str
    county: str
    state: str = "WI"
    survey_year: int = None
    survey_type: str = "comprehensive"
    stocking_records: List[StockingRecord] = None
    catch_rates: List[CatchRate] = None
    species_present: List[str] = None
    source_file: str = None
    extracted_at: str = None


class WisconsinDNRParser:
    """Parse Wisconsin DNR fisheries survey PDFs."""
    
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
        'pumpkinseed': r'pumpkinseed',
        'white_sucker': r'white sucker',
        'cisco': r'\bcisco\b',
        'lake_whitefish': r'lake whitefish',
    }
    
    def __init__(self):
        self.text = ""
        self.report = None
    
    def parse(self, pdf_path: str) -> WisconsinSurveyReport:
        """Parse a Wisconsin DNR survey PDF."""
        pdf_path = Path(pdf_path)
        
        with pdfplumber.open(pdf_path) as pdf:
            self.text = "\n".join(page.extract_text() or "" for page in pdf.pages)
        
        self.report = WisconsinSurveyReport(
            waterbody_name="",
            waterbody_code="",
            county="",
            source_file=str(pdf_path),
            extracted_at=datetime.now(timezone.utc).isoformat(),
            stocking_records=[],
            catch_rates=[],
            species_present=[]
        )
        
        self._extract_metadata()
        self._extract_stocking()
        self._extract_catch_rates()
        self._extract_species()
        
        return self.report
    
    def _extract_metadata(self):
        """Extract lake name, county, waterbody code - handles multiple formats."""
        
        # Format 1: "Survey Report for Lake Name, County County, WI"
        match = re.search(
            r'Survey Report for\s+([^,\n]+),\s+(\w+)\s+County',
            self.text, re.IGNORECASE
        )
        if match:
            self.report.waterbody_name = match.group(1).strip()
            self.report.county = match.group(2).strip()
        
        # Format 2: "Survey Report for Lake Name\nCounty County, Wisconsin"
        if not self.report.waterbody_name:
            match = re.search(
                r'(?:Survey Report|Fisheries Survey Report|Fishery Survey Report)\s+for\s+([^\n]+)\n\s*(\w+)\s+County',
                self.text, re.IGNORECASE
            )
            if match:
                self.report.waterbody_name = match.group(1).strip()
                self.report.county = match.group(2).strip()
        
        # Format 3: "LAKE: NAME COUNTY: COUNTY YEAR: YYYY" (Information Sheet)
        if not self.report.waterbody_name:
            match = re.search(
                r'LAKE:\s*(\w+)\s+COUNTY:\s*(\w+)\s+YEAR:\s*(\d{4})',
                self.text, re.IGNORECASE
            )
            if match:
                self.report.waterbody_name = match.group(1).strip() + " Lake"
                self.report.county = match.group(2).strip()
                self.report.survey_year = int(match.group(3))
        
        # Format 4: "Fishery Survey - Lake Name,\nCounty County, YYYY"
        if not self.report.waterbody_name:
            match = re.search(
                r'Fishery Survey\s*[-–]\s*([^,\n]+)[,\n]\s*(\w+)\s+County',
                self.text, re.IGNORECASE
            )
            if match:
                self.report.waterbody_name = match.group(1).strip()
                self.report.county = match.group(2).strip()
        
        # Waterbody code - multiple formats
        code_patterns = [
            r'Waterbody Code\s+(\d+)',
            r'WATERBODY IDENTIFICATION CODE\s+(\d+)',
            r'WBIC\s*(?:Code)?\s*[-–]?\s*(\d+)',
        ]
        for pattern in code_patterns:
            match = re.search(pattern, self.text, re.IGNORECASE)
            if match:
                self.report.waterbody_code = match.group(1)
                break
        
        # Survey year - if not already set
        if not self.report.survey_year:
            # Try "YYYY Comprehensive" or just a 4-digit year near the top
            year_match = re.search(r'(\d{4})\s*(?:Comprehensive|Fisheries|Survey)', self.text[:500])
            if year_match:
                self.report.survey_year = int(year_match.group(1))
            else:
                # Look for year in title area
                year_match = re.search(r'\b(20\d{2})\b', self.text[:500])
                if year_match:
                    self.report.survey_year = int(year_match.group(1))
    
    def _extract_stocking(self):
        """Extract fish stocking records."""
        stocking_section = self.text
        if "Appendix Table 1" in self.text:
            start = self.text.find("Appendix Table 1")
            end = self.text.find("Appendix Table 2", start)
            if end > start:
                stocking_section = self.text[start:end]
        elif "stocking" in self.text.lower():
            # Try to find stocking table section
            match = re.search(r'(stocking.{0,50}records?|fish.{0,30}stocking)', self.text, re.IGNORECASE)
            if match:
                start = max(0, match.start() - 100)
                stocking_section = self.text[start:start+3000]
        
        pattern = r'(\d{4})\s+(WALLEYE|MUSKELLUNGE|NORTHERN PIKE|LARGEMOUTH BASS|SMALLMOUTH BASS|BROOK TROUT|BROWN TROUT|RAINBOW TROUT|LAKE TROUT|MUSKY)\s+(SMALL FINGERLING|LARGE FINGERLING|FINGERLING|FRY|YEARLING|ADULT)\s+([\d,]+)\s+([\d.]+)'
        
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
        patterns = [
            (r'([\d.]+)\s*fish/acre', 'fish/acre'),
            (r'([\d.]+)\s*fish/net-night', 'fish/net-night'),
            (r'([\d.]+)\s*(?:fish/mile|per mile)', 'fish/mile'),
        ]
        
        seen = set()
        for species_key, species_pattern in self.SPECIES_PATTERNS.items():
            for line in self.text.split('\n'):
                line_lower = line.lower()
                if re.search(species_pattern, line_lower):
                    for pattern, unit in patterns:
                        match = re.search(pattern, line_lower)
                        if match:
                            rate = float(match.group(1))
                            key = (species_key, rate, unit)
                            if key not in seen:
                                seen.add(key)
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
    
    def _extract_species(self):
        """Find all species mentioned in the report."""
        for species_key, pattern in self.SPECIES_PATTERNS.items():
            if re.search(pattern, self.text, re.IGNORECASE):
                species_name = species_key.replace('_', ' ').title()
                if species_name not in self.report.species_present:
                    self.report.species_present.append(species_name)
    
    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self.report)
        data['stocking_records'] = [asdict(r) for r in self.report.stocking_records]
        data['catch_rates'] = [asdict(r) for r in self.report.catch_rates]
        return data
    
    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2)


if __name__ == '__main__':
    import sys
    if len(sys.argv) < 2:
        print("Usage: python wi_parser.py <pdf_path>")
        sys.exit(1)
    
    parser = WisconsinDNRParser()
    report = parser.parse(sys.argv[1])
    print(parser.to_json())
