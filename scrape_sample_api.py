"""Quick script to fetch and save honorees.php response sample."""
import json
from pathlib import Path

import requests

url = "https://awards.research.usf.edu/honorees/honorees.php"
r = requests.get(url)
r.raise_for_status()
data = r.json()
# Save first 3 items as sample
sample = data[:3] if isinstance(data, list) else data
Path("temp_honorees_api_sample.json").write_text(
    json.dumps(sample, indent=2), encoding="utf-8"
)
print(f"Total records: {len(data) if isinstance(data, list) else 'N/A'}")
print(f"Sample saved to temp_honorees_api_sample.json")
