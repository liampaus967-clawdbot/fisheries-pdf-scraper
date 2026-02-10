#!/usr/bin/env python3
"""Summarize extracted lake data"""
import json
import re
from pathlib import Path

def clean_lake_name(name, filename):
    """Extract clean lake name from structured data or filename"""
    if name and not name.startswith('Reports_'):
        return name.strip()
    
    # Parse from filename
    # Remove prefix/suffix patterns
    fname = Path(filename).stem
    fname = re.sub(r'^Reports_', '', fname)
    fname = re.sub(r'^\w+County', '', fname)  # Remove county prefix
    fname = re.sub(r'\d{4}.*$', '', fname)  # Remove year and everything after
    fname = re.sub(r'Comp.*$', '', fname, flags=re.I)
    fname = re.sub(r'Survey.*$', '', fname, flags=re.I)
    fname = re.sub(r'Assessment.*$', '', fname, flags=re.I)
    
    # Split camelCase
    fname = re.sub(r'([a-z])([A-Z])', r'\1 \2', fname)
    
    return fname.strip() or name

def get_species_count(data):
    """Count species in various data formats"""
    count = 0
    if isinstance(data.get('species_data'), list):
        count += len(data['species_data'])
    if isinstance(data.get('structured_data'), dict):
        sd = data['structured_data']
        if isinstance(sd.get('species_data'), list):
            count += len(sd['species_data'])
    if isinstance(data.get('stocking_records'), list):
        count += len(set(r.get('species', '') for r in data['stocking_records']))
    if isinstance(data.get('catch_rates'), list):
        count += len(set(r.get('species', '') for r in data['catch_rates']))
    return count

# Process all JSON files
lakes = []
for json_file in Path('data/processed').glob('*.json'):
    with open(json_file) as f:
        data = json.load(f)
    
    # Get lake name
    name = data.get('waterbody_name') or ''
    if isinstance(data.get('structured_data'), dict):
        name = name or data['structured_data'].get('waterbody_name', '')
    name = clean_lake_name(name, json_file.name)
    
    # Get county
    county = data.get('county') or ''
    if isinstance(data.get('structured_data'), dict):
        county = county or data['structured_data'].get('county', '')
    
    # Get species count
    species_count = get_species_count(data)
    
    # Get extraction method
    method = data.get('extraction_method', 'unknown')
    
    lakes.append({
        'name': name,
        'county': county,
        'species_count': species_count,
        'method': method,
        'file': json_file.name
    })

# Sort by species count (most data first)
lakes.sort(key=lambda x: -x['species_count'])

# Print summary
print(f"{'Lake Name':<35} {'County':<15} {'Species':<8} {'Method':<10}")
print("=" * 75)
for lake in lakes[:60]:
    if lake['species_count'] > 0:
        print(f"{lake['name'][:34]:<35} {lake['county'][:14]:<15} {lake['species_count']:<8} {lake['method']:<10}")

print(f"\n=== TOTAL: {sum(1 for l in lakes if l['species_count'] > 0)} lakes with fisheries data ===")
