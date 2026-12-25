"""Print the id of a common iPhone or iPad with the newest system."""
import json
import subprocess
import sys

kind = sys.argv[1]
devices = json.loads(subprocess.check_output(['xcrun', 'simctl', 'list', 'devices', 'available', '-j']))['devices']


def version(runtime):
    return [int(part) for part in runtime.split('iOS-')[1].split('-')]


newest = max((name for name in devices if 'iOS-' in name and any(x['name'].startswith(kind) for x in devices[name])), key=version)
found = [x for x in devices[newest] if x['name'].startswith(kind)]
# Not the largest, smallest or cheapest model: those come last.
found.sort(key=lambda x: any(word in x['name'] for word in ('Max', 'Plus', 'mini', '13-inch', 'Air', '16e', '17e')))
print(newest, found[0]['name'], file=sys.stderr)
print(found[0]['udid'])
