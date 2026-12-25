"""Give the screenshots of the UI tests the names used in the tests."""
import json
import sys
from pathlib import Path

for folder in map(Path, sys.argv[1:]):
    listing = folder / 'manifest.json'
    for test in json.loads(listing.read_text()) if listing.exists() else []:
        for item in test['attachments']:
            name = item['suggestedHumanReadableName'].split('_')[0]
            file = folder / item['exportedFileName']
            if name[:2].isdigit() and file.exists():
                file.rename(folder / f'{name}.png')
