"""
Suggest iNaturalist collection projects for andreiastra to join and write them to
reports/projects_to_join.md.

How it works:
  1. Gets the projects the user has already joined (/v1/projects?member_id=<numeric id>).
  2. Searches /v1/projects for collection projects with each keyword in KEYWORDS and
     drops the joined ones.  Only collection projects are checked: they collect
     observations from place and taxon rules, so joining changes none of your data.
     Each project's place rule is kept: a project with none collects worldwide, whatever
     its title says, and the report shows this in an Area column.
  3. For each candidate, counts the user's observations it would pick up
     (/v1/observations?project_id=<id>&user_id=<user>&per_page=0) and, for those that match
     something, how many of them are in Ireland (the same call plus place_id).
  4. Writes the matches in groups: place rule + Irish matches (recommended, niche), place
     rule + no Irish matches (trips), and no place rule (worldwide).

The per-project counts are cached in scripts/.cache/projects_to_join.json for
COUNTS_MAX_AGE_DAYS, and the cache is saved as it goes, so a stopped run resumes.
The first run makes one request per candidate (a few hundred, about 1 s apart).

Usage:
  ../.venv/bin/python scripts/projects_to_join.py            # use the cache
  ../.venv/bin/python scripts/projects_to_join.py --refresh  # count every project again
"""
import json
import os
import sys
import time
from datetime import datetime, timedelta

import requests

from config import API_BASE, CACHE_DIR, IRELAND_PLACE_ID, OUTPUT_DIR, THROTTLE_S, USER_ID

OUTPUT_FILE = os.path.join(OUTPUT_DIR, "projects_to_join.md")
CACHE_FILE = os.path.join(CACHE_DIR, "projects_to_join.json")
COUNTS_MAX_AGE_DAYS = 7
PROJECTS_URL = f"{API_BASE}/projects"
OBSERVATIONS_URL = f"{API_BASE}/observations"
PROJECT_PAGE = "https://www.inaturalist.org/projects"

PROJECTS_PER_PAGE = 100
MAX_SEARCH_PAGES = 1  # per keyword: the most relevant PROJECTS_PER_PAGE. Deeper pages are mostly worldwide noise.
RECOMMENDED_MIN = 5   # matches needed for the main table; fewer go under "Niche matches"
MIN_MEMBERS = 2       # projects with fewer members are skipped: a single member is only the owner
RETRIES = 3

# Search terms for candidate projects: places, sites and the marine groups in the
# user's life list.  A relevant project with an unusual name may still be missed.
KEYWORDS = [
    "ireland", "britain and ireland", "uk and ireland", "west cork", "cork",
    "lough hyne", "seasearch", "explore your shore", "north-east atlantic",
    "atlantic", "marine", "underwater", "scuba", "diving", "intertidal", "rockpool",
    "sponges", "anemones", "cnidaria", "hydrozoa", "jellyfish", "bryozoa", "tunicata",
    "annelida", "worms", "nemertea", "mollusca", "nudibranch", "seaslugs", "crustacea",
    "echinoderms", "fish", "seaweed", "algae", "shells",
]


def get_json(url, params):
    """GET with retries.  Raises after RETRIES failed attempts."""
    for attempt in range(1, RETRIES + 1):
        try:
            r = requests.get(url, params=params, timeout=30)
            r.raise_for_status()
            return r.json()
        except requests.RequestException as e:
            if attempt == RETRIES:
                raise
            print(f"  retry {attempt}/{RETRIES - 1} after error: {e}")
            time.sleep(THROTTLE_S * attempt * 2)


def user_numeric_id():
    return get_json(f"{API_BASE}/users/{USER_ID}", {})["results"][0]["id"]


def joined_project_ids(user_id):
    """IDs and titles of every project the user is a member of."""
    joined, page = {}, 1
    while True:
        data = get_json(PROJECTS_URL, {"member_id": user_id, "per_page": PROJECTS_PER_PAGE, "page": page})
        for p in data.get("results", []):
            joined[p["id"]] = p["title"]
        if page * PROJECTS_PER_PAGE >= data.get("total_results", 0):
            return joined
        page += 1
        time.sleep(THROTTLE_S)


def search_candidates(joined):
    """Collection projects found by KEYWORDS that the user hasn't joined: {id: {title, slug, place_ids, members}}."""
    found = {}
    for keyword in KEYWORDS:
        page = 1
        while page <= MAX_SEARCH_PAGES:
            data = get_json(PROJECTS_URL, {"q": keyword, "type": "collection",
                                           "per_page": PROJECTS_PER_PAGE, "page": page})
            for p in data.get("results", []):
                if p["id"] not in joined:
                    place_ids = [v for x in p.get("search_parameters", []) if x["field"] == "place_id"
                                 for v in x["value"]]
                    found[p["id"]] = {"title": p["title"], "slug": p["slug"], "place_ids": place_ids,
                                      "members": len(p.get("user_ids") or [])}
            time.sleep(THROTTLE_S)
            if page * PROJECTS_PER_PAGE >= data.get("total_results", 0):
                break
            page += 1
        print(f"  {keyword!r}: {len(found)} candidates so far")
    return found


def load_cache():
    try:
        with open(CACHE_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_cache(cache):
    os.makedirs(CACHE_DIR, exist_ok=True)
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(cache, f)


def fresh(entry):
    try:
        return datetime.now() - datetime.fromisoformat(entry["fetched"]) < timedelta(days=COUNTS_MAX_AGE_DAYS)
    except (KeyError, ValueError):
        return False


def count_obs(pid, **extra):
    """How many of the user's observations project `pid` would pick up."""
    params = {"project_id": pid, "user_id": USER_ID, "per_page": 0, **extra}
    return get_json(OBSERVATIONS_URL, params)["total_results"]


def overlap_counts(candidates, refresh):
    """Returns ({id: (count, count in Ireland)}, [ids that failed]).

    Counts come from the cache when fresh.  The Ireland count is only fetched for projects
    that match something."""
    cache = {} if refresh else load_cache()

    def needs_work(pid):
        entry = cache.get(str(pid))
        return (entry is None or not fresh(entry)
                or (entry["count"] > 0 and "ireland" not in entry))

    todo = [pid for pid in candidates if needs_work(pid)]
    print(f"Counting overlap: {len(candidates) - len(todo)} cached, {len(todo)} to fetch")
    failed = []
    for i, pid in enumerate(todo, 1):
        entry = cache.get(str(pid))
        try:
            if entry is not None and fresh(entry):
                entry = dict(entry)
            else:
                entry = {"count": count_obs(pid), "fetched": datetime.now().isoformat()}
                time.sleep(THROTTLE_S)
            if entry["count"] > 0:
                entry["ireland"] = count_obs(pid, place_id=IRELAND_PLACE_ID)
                time.sleep(THROTTLE_S)
        except requests.RequestException as e:
            print(f"  ⚠️  project {pid} ({candidates[pid]['title']}): {e}")
            failed.append(pid)
            continue
        cache[str(pid)] = entry
        if i % 10 == 0:
            save_cache(cache)
            print(f"  {i}/{len(todo)}")
    save_cache(cache)
    return ({pid: (cache[str(pid)]["count"], cache[str(pid)].get("ireland", 0))
             for pid in candidates if str(pid) in cache}, failed)


def link(pid, info):
    return f"[{info['title']}]({PROJECT_PAGE}/{info['slug']})"


def place_names(place_ids):
    """{place_id: name} for the first place of each matched project (used when it has only one)."""
    ids = sorted({i for i in place_ids if i})
    names = {}
    for start in range(0, len(ids), 50):
        chunk = ids[start:start + 50]
        data = get_json(f"{API_BASE}/places/{','.join(map(str, chunk))}", {"per_page": 50})
        names.update({p["id"]: p.get("display_name") or p["name"] for p in data.get("results", [])})
        time.sleep(THROTTLE_S)
    return names


def area(info, places):
    """Where the project collects.  No place rule means worldwide, whatever the title says."""
    ids = info.get("place_ids")
    if not ids:
        return "Worldwide (no place rule)"
    if len(ids) > 1:
        return f"{len(ids)} places"
    return places.get(ids[0], f"place {ids[0]}").strip()


def table(rows, candidates, places):
    if not rows:
        return ["None."]
    return (["| Project | Area | Your obs it covers | Of those, in Ireland |", "|---|---|--:|--:|"]
            + [f"| {link(pid, candidates[pid])} | {area(candidates[pid], places)} | {n} | {ie} |"
               for pid, n, ie in rows])


def render(ranked, candidates, joined, total_obs, failed, places, skipped):
    """`ranked` is [(project id, observations it covers, of those in Ireland)], most covered first."""
    worldwide = [r for r in ranked if not candidates[r[0]].get("place_ids")]
    placed = [r for r in ranked if candidates[r[0]].get("place_ids")]
    local = sorted((r for r in placed if r[2] > 0), key=lambda r: -r[2])
    elsewhere = [r for r in placed if r[2] == 0]
    main_rows = [r for r in local if r[2] >= RECOMMENDED_MIN]
    niche_rows = [r for r in local if r[2] < RECOMMENDED_MIN]
    lines = [
        "# iNaturalist projects to join\n",
        f"> Generated by `scripts/projects_to_join.py` from live iNaturalist data for `{USER_ID}` "
        f"({total_obs} observations). Per-project counts are cached for {COUNTS_MAX_AGE_DAYS} days.\n",
        f"Checked **{len(candidates)}** collection projects you haven't joined (found with "
        f"{len(KEYWORDS)} keyword searches; **{skipped}** more skipped for having fewer than "
        f"{MIN_MEMBERS} members). **{len(ranked)}** would pick up at least one of your "
        f"observations. You are already in **{len(joined)}** projects. Joining a collection project "
        f"changes none of your data.\n",
        "\"Of those, in Ireland\" is how many of the matched observations were made in Ireland, counted "
        "by iNaturalist. **Recommended** and **Niche** projects have a place rule and match some Irish "
        "observations. **Other places** have a place rule but match none, so they only fit your trips. "
        "Projects with **no place rule** collect their taxon from anywhere, whatever the title says "
        "(\"Nudibranchs of Florida Gulf Coast\" takes your Irish records too), so they are listed apart "
        "and need a judgement call. The Area column shows the place when a project has one, or how "
        "many places it lists. Projects often nest, so the counts overlap and shouldn't be added up. "
        "Terrestrial and one-off projects (ID-a-thon weeks, plants) can appear: skip them.\n",
    ]
    if failed:
        lines.append(f"⚠️ **{len(failed)}** project(s) could not be counted and are missing "
                     f"from this list. Rerun to retry them.\n")
    lines.append(f"## Recommended: place rule, {RECOMMENDED_MIN}+ of your Irish observations\n")
    lines += table(main_rows, candidates, places)
    lines.append(f"\n## Niche matches: place rule, 1–{RECOMMENDED_MIN - 1} Irish observations\n")
    lines += table(niche_rows, candidates, places)
    lines.append("\n## Other places: place rule, none of your Irish observations\n")
    lines.append("These match observations from your trips, not your Irish dives.\n")
    lines += table(elsewhere, candidates, places)
    lines.append("\n## Worldwide, no place rule\n")
    lines.append("The title may name a region, but nothing limits the project to it. Join one only if "
                 "its taxon scope suits you, for example a general group such as sponges or seaweeds.\n")
    lines += table(worldwide, candidates, places)
    lines.append("\n## Already joined\n")
    lines += [f"- {title}" for title in sorted(joined.values(), key=str.lower)]
    return "\n".join(lines) + "\n"


def main():
    """Write the report. Returns a warning string if some projects could not be counted, else None."""
    refresh = "--refresh" in sys.argv
    user_id = user_numeric_id()
    print(f"Fetching joined projects for {USER_ID} ({user_id})…")
    joined = joined_project_ids(user_id)
    print(f"  {len(joined)} joined. Searching candidates…")
    found = search_candidates(joined)
    candidates = {pid: c for pid, c in found.items() if c["members"] >= MIN_MEMBERS}
    skipped = len(found) - len(candidates)
    print(f"  {skipped} skipped with fewer than {MIN_MEMBERS} members, {len(candidates)} left")
    counts, failed = overlap_counts(candidates, refresh)
    ranked = sorted(((pid, n, ie) for pid, (n, ie) in counts.items() if n > 0),
                    key=lambda r: (-r[1], candidates[r[0]]["title"].lower()))
    total_obs = get_json(OBSERVATIONS_URL, {"user_id": USER_ID, "per_page": 0})["total_results"]
    places = place_names((candidates[pid].get("place_ids") or [None])[0] for pid, _, _ in ranked)
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.write(render(ranked, candidates, joined, total_obs, failed, places, skipped))
    print(f"Saved {len(ranked)} projects with a match → {os.path.normpath(OUTPUT_FILE)}")
    if failed:
        warning = (f"{len(failed)} project(s) could not be counted for projects_to_join.py. "
                   f"Rerun to retry them.")
        print(f"⚠️  {warning}")
        return warning
    return None


if __name__ == "__main__":
    main()
