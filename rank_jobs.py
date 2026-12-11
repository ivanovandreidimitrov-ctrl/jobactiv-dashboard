import json

with open('jobs.json') as f:
    data = json.load(f)

jobs = data['jobs']
print(f"Total joburi in baza: {data['total_jobs']} (scraped: {len(jobs)})")

keywords = ['construction tech', 'proptech', 'aec', 'digital construction',
            'ai', 'automation', 'edilia', 'bim', 'digital twin', 'saas',
            'software engineer', 'full stack', 'backend', 'python', 'react',
            'prop tech', 'real estate tech', 'data center']

matches = []
for j in jobs:
    title = (j.get('title') or '').lower()
    company = (j.get('company') or '').lower()
    desc = (j.get('description') or '').lower()
    text = title + ' ' + company + ' ' + desc
    score = sum(1 for k in keywords if k in text)
    if score > 0:
        matches.append((score, j))

matches.sort(key=lambda x: -x[0])
print(f'Joburi relevante pentru profil: {len(matches)}')
print('Top 3:')
for s, j in matches[:3]:
    print(f'  [{s}] {j.get("title")} @ {j.get("company")} ({j.get("source")})')
    print(f'       {j.get("url","")[:110]}')
