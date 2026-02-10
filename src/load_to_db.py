#!/usr/bin/env python3
"""Load extracted JSON data into fisheries.surveys table"""

import json
import psycopg2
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

loaded = 0
for json_file in Path('data/processed').glob('*.json'):
    with open(json_file) as f:
        data = json.load(f)
    
    lake = data.get('waterbody_name', '').strip()
    county = data.get('county', '').strip()
    wbic = data.get('waterbody_code', '').strip()
    survey_year = data.get('survey_year')
    
    if not lake:
        print(f"Skipping {json_file.name} - no lake name")
        continue
    
    print(f"Loading: {lake}, {county} County")
    
    # Load stocking records
    for rec in data.get('stocking_records', []):
        species_name = rec['species'].lower()
        species_id = species_map.get(species_name)
        
        cur.execute("""
            INSERT INTO fisheries.surveys (
                source_id, country, state_province, county,
                waterbody_name, waterbody_type, state_waterbody_id,
                survey_year, survey_type,
                species_id, species_original, count,
                length_mm, raw_data
            ) VALUES (
                %s, 'US', 'WI', %s,
                %s, 'lake', %s,
                %s, %s,
                %s, %s, %s,
                %s, %s
            )
        """, (
            source_id, county,
            lake, wbic or None,
            rec['year'], 'stocking',
            species_id, rec['species'], rec['count'],
            rec['avg_length_inches'] * 25.4,  # inches to mm
            json.dumps(rec)
        ))
        loaded += 1
    
    # Load catch rates as survey observations
    for cr in data.get('catch_rates', []):
        species_name = cr['species'].lower()
        species_id = species_map.get(species_name)
        
        cur.execute("""
            INSERT INTO fisheries.surveys (
                source_id, country, state_province, county,
                waterbody_name, waterbody_type, state_waterbody_id,
                survey_year, survey_type,
                species_id, species_original, cpue,
                effort_units, raw_data
            ) VALUES (
                %s, 'US', 'WI', %s,
                %s, 'lake', %s,
                %s, %s,
                %s, %s, %s,
                %s, %s
            )
        """, (
            source_id, county,
            lake, wbic or None,
            survey_year, 'survey',
            species_id, cr['species'], cr['rate'],
            cr['unit'],
            json.dumps(cr)
        ))
        loaded += 1

conn.commit()
print(f"\nLoaded {loaded} records into fisheries.surveys")
cur.close()
conn.close()
