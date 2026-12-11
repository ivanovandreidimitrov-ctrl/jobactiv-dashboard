import json
data = json.load(open('jobs.json', encoding='utf-8'))
jobs = data if isinstance(data, list) else data.get('jobs', [])
print(f'Total: {len(jobs)} joburi')
for j in jobs:
    t = str(j.get('title','?'))[:70]
    c = str(j.get('company','?'))[:30]
    s = str(j.get('source','?'))
    loc = str(j.get('location',''))[:25]
    print(f'- {t} | {c} | {s} | {loc}')
