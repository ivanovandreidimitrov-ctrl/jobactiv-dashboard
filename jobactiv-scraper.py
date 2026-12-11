#!/usr/bin/env python3
"""
JobActiv Scraper — extrage oferte de muncă de pe multiple platforme
și le salvează în jobs.json pentru dashboard.

Platforme:
- RemoteOK (API JSON gratuit)
- Himalayas (API JSON gratuit)
- We Work Remotely (RSS feed)
- Wellfound (scrapare HTML — fallback)
- Bestjobs (scrapare HTML — fallback)

Usage:
    python jobactiv-scraper.py [--keywords "construction tech,propTech,AEC"]
    python jobactiv-scraper.py --dashboard  # copiază jobs.json în repo dashboard

Output: jobs.json cu oferte normalizate.
"""

import json
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
import re
import os
import sys
import time
from datetime import datetime, timezone

# === Config ===
KEYWORDS_DEFAULT = [
    "construction technology", "propTech", "AEC automation",
    "edilizia 4.0", "digital construction", "construction tech",
    "building information modeling", "BIM", "AI construction",
    "automation construction", "site manager", "project coordinator",
    "construction manager", "site coordinator", "edilizia digitale",
    "digitalizzazione edilizia", "cantiere digitale",
]

REMOTE_OK_API = "https://remoteok.com/api"
WWR_RSS = "https://weworkremotely.com/remote-jobs.rss"
EJOBS_SEARCH = "https://www.ejobs.ro/locuri-de-munca?q="
REMOTIVE_API = "https://remotive.com/api/remote-jobs?limit=100"
JUSTREMOTE_RSS = "https://justremote.co/remote-jobs/rss"
WORKING_NOMADS_API = "https://workingnomads.com/api/exposed_jobs/"
HIMALAYAS_API = "https://himalayas.app/jobs/api"
INDEED_IT_RSS = "https://it.indeed.com/rss?q="  # 403 blockat
HN_JOBS = "https://news.ycombinator.com/jobs"
LINKEDIN_API = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
INFOJOBS_SEARCH = "https://www.infojobs.it/locuri-di-lavoro?keyword="
INDEED_COM_RSS = "https://www.indeed.com/rss?q="

OUTPUT_FILE = os.path.join(os.path.dirname(__file__), "jobs.json")
DASHBOARD_REPO = os.path.join(os.path.dirname(__file__), "..", "..", "projects", "jobactiv")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "ro-RO,ro;q=0.9,en;q=0.8",
}

def fetch_url(url, timeout=15):
    """Fetch URL cu error handling."""
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read()
            # Detect encoding
            encoding = resp.headers.get_content_charset() or "utf-8"
            return data.decode(encoding, errors="replace")
    except Exception as e:
        print(f"  [ERR] {url}: {e}")
        return None

def matches_keywords(text, keywords):
    """Verifică dacă textul conține vreun keyword."""
    text_lower = text.lower()
    for kw in keywords:
        if kw.lower() in text_lower:
            return True
    return False

def normalize_job(source, job_id, title, company, url, location, tags, description, posted_at):
    """Normalizează un job în format统一."""
    return {
        "id": f"{source}-{job_id}",
        "source": source,
        "title": title or "—",
        "company": company or "—",
        "url": url or "",
        "location": location or "Remote",
        "tags": tags or [],
        "description": (description or "")[:500],
        "posted_at": posted_at or datetime.now(timezone.utc).isoformat(),
        "scraped_at": datetime.now(timezone.utc).isoformat(),
    }

# === RemoteOK ===
def scrape_remoteok(keywords):
    """RemoteOK are API JSON gratuit, fără auth."""
    print("[RemoteOK] Fetching API...")
    data = fetch_url(REMOTE_OK_API)
    if not data:
        return []
    try:
        jobs_raw = json.loads(data)
    except json.JSONDecodeError:
        print("  [ERR] RemoteOK: JSON parse failed")
        return []
    
    # Primul element e metadata, restul sunt joburi
    if isinstance(jobs_raw, list) and len(jobs_raw) > 1:
        jobs_raw = jobs_raw[1:]
    elif isinstance(jobs_raw, dict) and "jobs" in jobs_raw:
        jobs_raw = jobs_raw["jobs"]
    
    results = []
    for job in jobs_raw:
        if not isinstance(job, dict):
            continue
        title = job.get("position") or job.get("title") or ""
        company = job.get("company") or ""
        desc = job.get("description") or job.get("tags") or ""
        tags = job.get("tags", [])
        if isinstance(tags, str):
            tags = [t.strip() for t in tags.split(",")]
        url = job.get("url") or job.get("apply_url") or ""
        if url and not url.startswith("http"):
            url = "https://remoteok.com" + url
        location = job.get("location") or "Remote"
        posted = job.get("date") or job.get("posted_at")
        
        full_text = f"{title} {company} {desc} {' '.join(tags)}"
        if matches_keywords(full_text, keywords):
            results.append(normalize_job(
                "remoteok", job.get("id", ""), title, company, url,
                location, tags, desc, posted
            ))
    print(f"  [OK] RemoteOK: {len(results)} joburi găsite")
    return results

# === Himalayas (dezactivat — API vechi 404) ===
def scrape_himalayas(keywords):
    return []

# === We Work Remotely (RSS) ===
def scrape_wwr(keywords):
    """WWR are RSS feeds gratuite."""
    print("[WWR] Fetching RSS...")
    results = []
    for feed_url in [WWR_RSS]:
        data = fetch_url(feed_url)
        if not data:
            continue
        try:
            root = ET.fromstring(data)
        except ET.ParseError:
            print(f"  [ERR] WWR RSS parse failed: {feed_url}")
            continue
        
        for item in root.findall(".//item"):
            title_el = item.find("title")
            link_el = item.find("link")
            desc_el = item.find("description")
            pub_el = item.find("pubDate")
            
            title = title_el.text if title_el is not None else ""
            # WWR format: "Company: Job Title"
            company = ""
            if ": " in title:
                company, title = title.split(": ", 1)
            
            url = link_el.text if link_el is not None else ""
            desc = desc_el.text if desc_el is not None else ""
            # Strip HTML from description
            desc = re.sub(r'<[^>]+>', ' ', desc).strip()
            posted = pub_el.text if pub_el is not None else ""
            
            full_text = f"{title} {company} {desc}"
            if matches_keywords(full_text, keywords):
                results.append(normalize_job(
                    "wwr", hash(url), title, company, url,
                    "Remote", [], desc[:300], posted
                ))
    print(f"  [OK] WWR: {len(results)} joburi găsite")
    return results

# === Bestjobs (HTML scrape — reparat 2026-11-26) ===
def scrape_bestjobs(keywords):
    """Bestjobs — caută pe pagina corectă de căutare."""
    print("[Bestjobs] Fetching...")
    results = []
    queries = ["constructii", "BIM", "project manager", "tehnologie constructii"]
    seen = set()
    for q in queries:
        # URL corect de căutare Bestjobs
        search_url = "https://www.bestjobs.ro/locuri-de-munca?q=" + urllib.parse.quote(q)
        data = fetch_url(search_url)
        if not data:
            continue
        # Linkuri către anunțuri: /locuri-de-munca/{slug}/{id} sau /job/{slug}/{id}
        job_pattern = r'href="(/locuri-de-munca/[a-z0-9-]+/\d+|/[a-z-]*job[a-z-]*/[a-z0-9-]+/\d+)"'
        for url_path in re.findall(job_pattern, data, re.IGNORECASE):
            full_url = "https://www.bestjobs.ro" + url_path
            if full_url in seen:
                continue
            seen.add(full_url)
            slug = url_path.split("/")[-2] if "/" in url_path else url_path
            title = slug.replace("-", " ").title()
            full_text = f"{title} {q}"
            if matches_keywords(full_text, keywords) or q.lower() in ["bim", "constructii"]:
                results.append(normalize_job(
                    "bestjobs", url_path.split("/")[-1], title, "", full_url,
                    "Romania", [q], "", ""
                ))
        time.sleep(1)
    print(f"  [OK] Bestjobs: {len(results)} joburi găsite")
    return results

# === eJobs.ro (HTML scrape — reparat 2026-11-26) ===
def scrape_ejobs(keywords):
    """eJobs.ro — pattern corect: /user/locuri-de-munca/{slug}/{id}."""
    print("[eJobs] Fetching...")
    results = []
    seen = set()
    # Căutări relevante pentru profilul Andrei
    queries = [
        "constructii", "BIM", "project manager constructii", "tehnologie constructii",
        "digitalizare constructii", "site manager", "coordonator santier",
        "inginer constructii", "tehnician BIM", "AutoCAD", "Revit",
        "sef santier", "diriginte santier", "desenator tehnic", "topograf"
    ]
    RELEVANT = ["construct", "bim", "santier", "inginer", "tehnician", "tehnic",
                "coordonator", "manager", "proiect", "desenator", "topograf", "sef", "diriginte",
                "instalator", "electrician", "mecanic", "calitate", "pv", "solar", "fotovoltaic",
                "automatizare", "digital", "autocad", "revit", "cad", "arhitect"]
    EXCLUDE = ["verkaufer", "lehrling", "mitarbeiter", "spar", "kassa", "feinkost", "pizza",
               "crupier", "game", "cabin crew", "emirates", "broker asigurare", "consilier juridic",
               "avocat", "medical", "asistent medical", "sap", "german"]
    for kw in queries:
        search_url = EJOBS_SEARCH + urllib.parse.quote(kw)
        data = fetch_url(search_url, timeout=20)
        if not data:
            continue
        job_pattern = r'/user/locuri-de-munca/([a-z0-9-]+)/(\d+)'
        for slug, job_id in re.findall(job_pattern, data):
            full_url = f"https://www.ejobs.ro/user/locuri-de-munca/{slug}/{job_id}"
            if full_url in seen:
                continue
            seen.add(full_url)
            title_lower = slug.replace("-", " ")
            if any(ex in title_lower for ex in EXCLUDE):
                continue
            if not any(rel in title_lower for rel in RELEVANT):
                continue
            title = title_lower.strip().title()
            results.append(normalize_job(
                "eJobs", job_id, title, "", full_url,
                "Romania", [kw], "", ""
            ))
        time.sleep(1)
    print(f"  [OK] eJobs: {len(results)} joburi găsite (după filtru strict)")
    return results

# === Remotive (API JSON gratuit) ===
def scrape_remotive(keywords):
    """Remotive API JSON — fără auth, 100 joburi per call."""
    print("[Remotive] Fetching API...")
    data = fetch_url(REMOTIVE_API, timeout=20)
    if not data:
        return []
    try:
        jobs = json.loads(data).get("jobs", [])
    except Exception as e:
        print(f"  [ERR] Remotive JSON parse: {e}")
        return []
    results = []
    for j in jobs:
        title = j.get("title", "")
        text = (title + " " + j.get("description", "") + " " + " ".join(j.get("tags", []))).lower()
        if not matches_keywords(text, keywords):
            continue
        results.append(normalize_job(
            "remotive", j.get("id", ""), title, j.get("company_name", ""),
            j.get("url", ""), j.get("candidate_required_location", "Remote"),
            j.get("tags", []), j.get("description", ""), j.get("publication_date", "")
        ))
    print(f"  [OK] Remotive: {len(results)} joburi găsite")
    return results

# === JustRemote (RSS) ===
def scrape_justremote(keywords):
    print("[JustRemote] Fetching RSS...")
    return _scrape_rss_generic(JUSTREMOTE_RSS, "justremote", keywords)

# === Working Nomads (API JSON) ===
def scrape_workingnomads(keywords):
    """Working Nomads API JSON gratuit."""
    print("[WorkingNomads] Fetching API...")
    data = fetch_url(WORKING_NOMADS_API, timeout=20)
    if not data:
        return []
    try:
        jobs = json.loads(data)
    except Exception as e:
        print(f"  [ERR] WorkingNomads JSON parse: {e}")
        return []
    results = []
    for j in jobs[:200]:
        title = j.get("title", "")
        text = (title + " " + (j.get("tags") or "")).lower()
        if not matches_keywords(text, keywords):
            continue
        results.append(normalize_job(
            "workingnomads", str(j.get("id", "")), title, j.get("company_name", ""),
            j.get("url", ""), j.get("location", "Remote"),
            [j.get("category", "")], j.get("description", "") or "", j.get("pub_date", "")
        ))
    print(f"  [OK] WorkingNomads: {len(results)} joburi găsite")
    return results

def _scrape_rss_generic(feed_url, source_name, keywords):
    """Helper generic pentru RSS-uri."""
    data = fetch_url(feed_url, timeout=20)
    if not data:
        return []
    results = []
    try:
        root = ET.fromstring(data)
        items = root.findall(".//item")
        for item in items:
            title_el = item.find("title")
            link_el = item.find("link")
            desc_el = item.find("description")
            title = title_el.text if title_el is not None and title_el.text else ""
            link = link_el.text if link_el is not None and link_el.text else ""
            desc = desc_el.text if desc_el is not None and desc_el.text else ""
            if not matches_keywords(title + " " + desc, keywords):
                continue
            company = ""
            if ":" in title:
                company, title = title.split(":", 1)
                company = company.strip()
                title = title.strip()
            results.append(normalize_job(
                source_name, link, title, company, link, "Remote", [], desc, ""
            ))
    except Exception as e:
        print(f"  [ERR] {source_name} RSS parse: {e}")
    print(f"  [OK] {source_name}: {len(results)} joburi găsite")
    return results


# === Indeed (RSS Italia + Global) ===
def scrape_indeed(keywords):
    """Indeed RSS feeds — Italia și global."""
    results = []
    queries = ["tecnico di cantiere", "site manager", "project manager costruzioni",
               "BIM coordinator", "capo cantiere", "construction manager",
               "direttore di cantiere", "responsabile di cantiere",
               "construction technology", "proptech", "BIM", "digital construction"]
    seen = set()
    for q in queries:
        for base, src_name in [(INDEED_IT_RSS + urllib.parse.quote(q) + "&l=Italia", "indeed-it"),
                                (INDEED_COM_RSS + urllib.parse.quote(q), "indeed")]:
            data = fetch_url(base, timeout=15)
            if not data:
                continue
            try:
                root = ET.fromstring(data)
                for item in root.findall(".//item"):
                    t = item.find("title")
                    l = item.find("link")
                    d = item.find("description")
                    if t is None or not t.text:
                        continue
                    title = t.text
                    link = l.text if l is not None and l.text else ""
                    if link in seen:
                        continue
                    seen.add(link)
                    desc = d.text if d is not None and d.text else ""
                    # extrage compania din titlu "Titolo - Compania - Locație"
                    company = ""
                    if " - " in title:
                        parts = title.split(" - ")
                        if len(parts) >= 3:
                            title = parts[0]
                            company = parts[1]
                    results.append(normalize_job(src_name, link, title, company, link, "Italia" if "it" in src_name else "Global", [q], desc, ""))
            except Exception as e:
                print(f"  [ERR] {src_name} parse: {e}")
            time.sleep(0.5)
    print(f"  [OK] Indeed: {len(results)} joburi găsite")
    return results


# === Hacker News "Who is hiring" (HTML) ===
def scrape_hn(keywords):
    """HN jobs page — parsează linkurile de joburi."""
    print("[HN Jobs] Fetching...")
    data = fetch_url(HN_JOBS, timeout=15)
    if not data:
        return []
    results = []
    # pattern: <a href="..." class="...">Title (Month Year)</a>
    for m in re.finditer(r'<a href="([^"]+)"[^>]*class="[^"]*storylink[^"]*"[^>]*>([^<]+)</a>', data):
        url, title = m.group(1), m.group(2).strip()
        if not matches_keywords(title + " " + url, keywords + ["hiring", "Y Combinator"]):
            continue
        results.append(normalize_job("hn", url, title, "YC Startup", url if url.startswith("http") else "https://news.ycombinator.com" + url, "Remote/US", [], title, ""))
    # fallback: orice link extern
    if not results:
        for m in re.finditer(r'href="(https?://(?!news.ycombinator)[^"]+)"[^>]*>([^<]{15,120})</a>', data):
            url, title = m.group(1), m.group(3).strip()
            if matches_keywords(title, keywords):
                results.append(normalize_job("hn", url, title, "", url, "Remote", [], title, ""))
    print(f"  [OK] HN: {len(results)} joburi găsite")
    return results

# === LinkedIn Guest API (HTML scraping) ===
def scrape_linkedin(keywords):
    """LinkedIn guest jobs API — caută în Italia și global."""
    results = []
    queries = [
        ("tecnico di cantiere", "Italia"), ("capo cantiere", "Italia"),
        ("site manager", "Italy"), ("construction manager", "Italy"),
        ("BIM coordinator", "Italy"), ("project manager costruzioni", "Italia"),
        ("direttore lavori", "Italia"), ("responsabile cantiere", "Italia"),
        ("proptech", "Italy"), ("construction technology", "Italy"),
    ]
    seen = set()
    for q, loc in queries:
        url = f"{LINKEDIN_API}?keywords={urllib.parse.quote(q)}&location={urllib.parse.quote(loc)}&start=0"
        data = fetch_url(url, timeout=15)
        if not data:
            continue
        # extrage joburi din HTML: title + company + link
        for m in re.finditer(r'data-job-id="(\d+)"', data):
            jid = m.group(1)
            if jid in seen:
                continue
            seen.add(jid)
        # caută titluri
        titles = re.findall(r'base-search-card__title[^>]*>([^<]+)<', data)
        companies = re.findall(r'base-search-card__subtitle[^>]*>.*?aria-hidden="true"[^>]*>([^<]+)<', data, re.S)
        links = re.findall(r'href="(https://[^"]*linkedin\.com/jobs/view/[^"]+)"', data)
        for i, title in enumerate(titles[:20]):
            t = title.strip()
            if not t or not matches_keywords(t.lower(), keywords):
                continue
            link = links[i] if i < len(links) else f"https://www.linkedin.com/jobs/view/{seen.pop() if seen else ''}"
            comp = companies[i].strip() if i < len(companies) else ""
            results.append(normalize_job("linkedin", link, t, comp, link, loc, [q], t, ""))
    print(f"  [OK] LinkedIn: {len(results)} joburi găsite")
    return results


# === InfoJobs Italia (HTML scrape) ===
def scrape_infojobs(keywords):
    """InfoJobs.it — caută joburi în Italia."""
    results = []
    queries = ["tecnico di cantiere", "capo cantiere", "site manager",
               "project manager costruzioni", "BIM coordinator", "direttore lavori",
               "responsabile cantiere", "construction manager", "cantiere",
               "edilizia", "geometra", "ingegnere civile"]
    seen = set()
    for q in queries:
        url = INFOJOBS_SEARCH + urllib.parse.quote(q)
        data = fetch_url(url, timeout=15)
        if not data:
            continue
        # InfoJobs: linkuri către joburi
        for m in re.finditer(r'href="(/offerta/([0-9a-z-]+)/[^"]*)"', data):
            slug_path, slug_id = m.group(1), m.group(2)
            full = "https://www.infojobs.it" + slug_path
            if full in seen:
                continue
            seen.add(full)
            # caută titlul în apropiere
            idx = m.end()
            chunk = data[idx:idx+500]
            tm = re.search(r'>([^<]{10,100})</', chunk)
            title = tm.group(1).strip() if tm else slug_id.replace("-", " ").title()
            if not matches_keywords(title.lower(), keywords + ["cantiere", "edilizia", "costruzioni", "construction"]):
                continue
            results.append(normalize_job("infojobs", slug_id, title, "", full, "Italia", [q], title, ""))
        time.sleep(0.8)
    print(f"  [OK] InfoJobs: {len(results)} joburi găsite")
    return results

# === Main ===
def main():
    keywords = KEYWORDS_DEFAULT
    if "--keywords" in sys.argv:
        idx = sys.argv.index("--keywords")
        if idx + 1 < len(sys.argv):
            keywords = [k.strip() for k in sys.argv[idx + 1].split(",")]
    
    print(f"=== JobActiv Scraper v1.0 ===")
    print(f"Keywords: {', '.join(keywords[:5])}...")
    print()
    
    all_jobs = []
    
    # RemoteOK (API JSON — cel mai reliable)
    try:
        all_jobs.extend(scrape_remoteok(keywords))
    except Exception as e:
        print(f"  [ERR] RemoteOK: {e}")
    
    time.sleep(1)
    
    # Himalayas (API JSON)
    try:
        all_jobs.extend(scrape_himalayas(keywords))
    except Exception as e:
        print(f"  [ERR] Himalayas: {e}")
    
    time.sleep(1)
    
    # We Work Remotely (RSS)
    try:
        all_jobs.extend(scrape_wwr(keywords))
    except Exception as e:
        print(f"  [ERR] WWR: {e}")
    
    time.sleep(1)
    
    # Bestjobs (HTML scrape)
    try:
        all_jobs.extend(scrape_bestjobs(keywords))
    except Exception as e:
        print(f"  [ERR] Bestjobs: {e}")

    time.sleep(1)

    # eJobs.ro
    try:
        all_jobs.extend(scrape_ejobs(keywords))
    except Exception as e:
        print(f"  [ERR] eJobs: {e}")
    
    time.sleep(1)
    
    # Remotive (API JSON)
    try:
        all_jobs.extend(scrape_remotive(keywords))
    except Exception as e:
        print(f"  [ERR] Remotive: {e}")
    
    time.sleep(1)
    
    # JustRemote (RSS)
    try:
        all_jobs.extend(scrape_justremote(keywords))
    except Exception as e:
        print(f"  [ERR] JustRemote: {e}")
    
    time.sleep(1)
    
    # Working Nomads (API JSON)
    try:
        all_jobs.extend(scrape_workingnomads(keywords))
    except Exception as e:
        print(f"  [ERR] WorkingNomads: {e}")
    
    time.sleep(1)
    
    # Indeed (RSS IT + global)
    try:
        all_jobs.extend(scrape_indeed(keywords))
    except Exception as e:
        print(f"  [ERR] Indeed: {e}")
    
    time.sleep(1)
    
    # Hacker News
    try:
        all_jobs.extend(scrape_hn(keywords))
    except Exception as e:
        print(f"  [ERR] HN: {e}")
    
    time.sleep(1)
    
    # LinkedIn
    try:
        all_jobs.extend(scrape_linkedin(keywords))
    except Exception as e:
        print(f"  [ERR] LinkedIn: {e}")
    
    time.sleep(1)
    
    # InfoJobs Italia
    try:
        all_jobs.extend(scrape_infojobs(keywords))
    except Exception as e:
        print(f"  [ERR] InfoJobs: {e}")
    
    # Deduplicate by URL
    seen_urls = set()
    unique_jobs = []
    for job in all_jobs:
        if job["url"] and job["url"] not in seen_urls:
            seen_urls.add(job["url"])
            unique_jobs.append(job)
        elif not job["url"]:
            unique_jobs.append(job)
    
    # Sort by posted_at (newest first)
    unique_jobs.sort(key=lambda j: j.get("posted_at", ""), reverse=True)
    
    # Păstrează joburile adăugate manual (source *-manual) din jobs.json existent
    manual_jobs = []
    if os.path.exists(OUTPUT_FILE):
        try:
            with open(OUTPUT_FILE, encoding="utf-8") as f:
                old_data = json.load(f)
            manual_jobs = [j for j in old_data.get("jobs", []) if str(j.get("source", "")).endswith("-manual")]
        except Exception:
            pass
    for mj in manual_jobs:
        if mj["url"] not in seen_urls:
            unique_jobs.append(mj)
    unique_jobs.sort(key=lambda j: j.get("posted_at", ""), reverse=True)
    
    # Output
    output = {
        "last_updated": datetime.now(timezone.utc).isoformat(),
        "total_jobs": len(unique_jobs),
        "sources": list(set(j["source"] for j in unique_jobs)),
        "jobs": unique_jobs,
    }
    
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    
    print(f"\n=== Gata: {len(unique_jobs)} joburi unice ===")
    print(f"Salvat în: {OUTPUT_FILE}")
    
    # Copiază în dashboard repo dacă --dashboard
    if "--dashboard" in sys.argv:
        dest = os.path.join(DASHBOARD_REPO, "jobs.json")
        with open(dest, "w", encoding="utf-8") as f:
            json.dump(output, f, ensure_ascii=False, indent=2)
        print(f"Copiat în dashboard: {dest}")
    
    return unique_jobs

if __name__ == "__main__":
    jobs = main()