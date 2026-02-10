#!/usr/bin/env python3
"""Load extracted JSON data into fisheries.surveys table"""

import json
import psycopg2
import re
from pathlib import Path

conn = psycopg2.connect(
    host="river-router-db.c6xmmyu04pdo.us-east-1.rds.amazonaws.com",
    database="river_router",
    user="river_router",
    password="Pacific1ride"
)
cur = conn.cursor()

# Get WI source_id
cur.execute("SELECT id FROM fisheries.data_sources WHERE state_province = 'WI'")
row = cur.fetchone()
source_id = row[0] if row else 1

# Get species mapping
cur.execute("SELECT LOWER(common_name), id FROM fisheries.species")
species_map = {row[0]: row[1] for row in cur.fetchall()}

def clean_waterbody_name(name, filename):
    """Extract clean waterbody name from data or filename"""
    if name and not name.startswith('Reports_') and name.lower() != 'null':
        return name.strip()
    
    # Parse from filename
    fname = Path(filename).stem
    fname = re.sub(r'^Reports_', '', fname)
    fname = re.sub(r'\d{4}.*$', '', fname)  # Remove year and everything after
    fname = re.sub(r'Comp.*$', '', fname, flags=re.I)
    fname = re.sub(r'Survey.*$', '', fname, flags=re.I)
    fname = re.sub(r'Assessment.*$', '', fname, flags=re.I)
    
    # Split camelCase
    fname = re.sub(r'([a-z])([A-Z])', r'\1 \2', fname)
    
    return fname.strip()

def get_waterbody_type(name, filename):
    """Determine if waterbody is lake or river"""
    text = (name + ' ' + filename).lower()
    if any(w in text for w in ['river', 'creek', 'stream', 'flowage']):
        return 'river'
    return 'lake'

def parse_year_from_filename(filename):
    """Extract survey year from filename"""
    match = re.search(r'(20\d{2})', filename)
    return int(match.group(1)) if match else None

def get_species_id(species_name):
    """Get species ID, adding new species if needed"""
    if not species_name:
        return None
    
    key = species_name.lower().strip()
    if key in species_map:
        return species_map[key]
    
    # Check if exists
    cur.execute("SELECT id FROM fisheries.species WHERE LOWER(common_name) = %s", (key,))
    result = cur.fetchone()
    if result:
        species_map[key] = result[0]
        return result[0]
    
    # Add new species
    cur.execute("""
        INSERT INTO fisheries.species (common_name, scientific_name) 
        VALUES (%s, %s)
        RETURNING id
    """, (species_name.title(), species_name.lower()))
    
    result = cur.fetchone()
    if result:
        species_map[key] = result[0]
        return result[0]
    
    return None

loaded = 0
skipped = 0

for json_file in sorted(Path('data/processed').glob('*.json')):
    with open(json_file) as f:
        data = json.load(f)
    
    # Get waterbody name from various sources
    waterbody = data.get('waterbody_name', '')
    if not waterbody and isinstance(data.get('structured_data'), dict):
        waterbody = data['structured_data'].get('waterbody_name', '')
    waterbody = clean_waterbody_name(waterbody, json_file.name)
    
    if not waterbody:
        print(f"Skipping {json_file.name} - no waterbody name")
        skipped += 1
        continue
    
    # Get county
    county = data.get('county', '')
    if not county and isinstance(data.get('structured_data'), dict):
        county = data['structured_data'].get('county', '')
    
    # Get waterbody type
    wb_type = get_waterbody_type(waterbody, json_file.name)
    
    # Get survey year
    survey_year = data.get('survey_year')
    if not survey_year and isinstance(data.get('structured_data'), dict):
        date = data['structured_data'].get('survey_date', '')
        if date:
            match = re.search(r'(20\d{2})', str(date))
            if match:
                survey_year = int(match.group(1))
    if not survey_year:
        survey_year = parse_year_from_filename(json_file.name)
    
    # Get WBIC if available
    wbic = data.get('waterbody_code') or data.get('wbic')
    if not wbic and isinstance(data.get('structured_data'), dict):
        wbic = data['structured_data'].get('wbic')
    
    print(f"Loading: {waterbody} ({wb_type}), {county or 'unknown'} County, {survey_year or 'unknown'}")
    
    records_for_waterbody = 0
    
    # Load from structured_data.species_data (LLM extraction)
    if isinstance(data.get('structured_data'), dict):
        species_data = data['structured_data'].get('species_data', [])
        if isinstance(species_data, list):
            for sp in species_data:
                if not isinstance(sp, dict):
                    continue
                species_name = sp.get('species', '')
                if not species_name:
                    continue
                
                species_id = get_species_id(species_name)
                
                # Convert length to mm if in inches
                length_mm = None
                if sp.get('avg_length_inches'):
                    try:
                        length_mm = float(sp['avg_length_inches']) * 25.4
                    except:
                        pass
                
                cur.execute("""
                    INSERT INTO fisheries.surveys (
                        source_id, country, state_province, county,
                        waterbody_name, waterbody_type, state_waterbody_id,
                        survey_year, survey_type,
                        species_id, species_original, count,
                        length_mm, cpue, raw_data
                    ) VALUES (
                        %s, 'US', 'WI', %s,
                        %s, %s, %s,
                        %s, 'survey',
                        %s, %s, %s,
                        %s, %s, %s
                    )
                """, (
                    source_id, county or None,
                    waterbody, wb_type, wbic,
                    survey_year,
                    species_id, species_name, sp.get('count'),
                    length_mm, sp.get('cpue'),
                    json.dumps(sp)
                ))
                loaded += 1
                records_for_waterbody += 1
    
    # Load stocking records
    for rec in data.get('stocking_records', []):
        species_name = rec.get('species', '')
        if not species_name:
            continue
        
        species_id = get_species_id(species_name)
        
        length_mm = None
        if rec.get('avg_length_inches'):
            try:
                length_mm = float(rec['avg_length_inches']) * 25.4
            except:
                pass
        
        cur.execute("""
            INSERT INTO fisheries.surveys (
                source_id, country, state_province, county,
                waterbody_name, waterbody_type, state_waterbody_id,
                survey_year, survey_type,
                species_id, species_original, count,
                length_mm, raw_data
            ) VALUES (
                %s, 'US', 'WI', %s,
                %s, %s, %s,
                %s, 'stocking',
                %s, %s, %s,
                %s, %s
            )
        """, (
            source_id, county or None,
            waterbody, wb_type, wbic,
            rec.get('year') or survey_year,
            species_id, species_name, rec.get('count'),
            length_mm,
            json.dumps(rec)
        ))
        loaded += 1
        records_for_waterbody += 1
    
    # Load catch rates
    for cr in data.get('catch_rates', []):
        species_name = cr.get('species', '')
        if not species_name:
            continue
        
        species_id = get_species_id(species_name)
        
        cur.execute("""
            INSERT INTO fisheries.surveys (
                source_id, country, state_province, county,
                waterbody_name, waterbody_type, state_waterbody_id,
                survey_year, survey_type,
                species_id, species_original, cpue,
                effort_units, raw_data
            ) VALUES (
                %s, 'US', 'WI', %s,
                %s, %s, %s,
                %s, 'survey',
                %s, %s, %s,
                %s, %s
            )
        """, (
            source_id, county or None,
            waterbody, wb_type, wbic,
            survey_year,
            species_id, species_name, cr.get('rate'),
            cr.get('unit'),
            json.dumps(cr)
        ))
        loaded += 1
        records_for_waterbody += 1
    
    if records_for_waterbody == 0:
        print(f"  -> No species data found")

conn.commit()
print(f"\n{'='*50}")
print(f"Loaded {loaded} records into fisheries.surveys")
print(f"Skipped {skipped} files (no waterbody name)")
cur.close()
conn.close()
