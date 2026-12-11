import json
data = json.load(open('jobs.json', encoding='utf-8'))
print(type(data))
if isinstance(data, dict):
    print(list(data.keys()))
    jobs = data.get('jobs', data)
else:
    jobs = data
for i, j in enumerate(jobs, 1):
    if isinstance(j, dict):
        print(f"{i}. [{j.get('source','?')}] {j.get('title','')} @ {j.get('company','')} - {j.get('location','')}")
    else:
        print(f"{i}. {j}")
