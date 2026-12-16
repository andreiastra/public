"""
One-off: suggest iNaturalist collection projects for andreiastra's Canary Islands
observations and write them to reports/projects_to_join_canary_islands.md.

Reuses the helpers of projects_to_join.py.  Differences from that script:
  - searches Canary Islands / Macaronesia keywords plus the taxon keywords;
  - only counts projects that can collect from the Canary Islands: no place rule, or a
    place rule that includes the archipelago (or an area around it, such as Spain);
  - counts the observations made in the Canary Islands (place CANARY_PLACE_ID), not Ireland;
  - doesn't cache, since it is meant to be run once.

Usage:
  ../.venv/bin/python -u scripts/projects_to_join_canary_islands.py
"""
import os
import time

import requests

import projects_to_join as ptj
from config import API_BASE, OUTPUT_DIR, THROTTLE_S, USER_ID

OUTPUT_FILE = os.path.join(OUTPUT_DIR, "projects_to_join_canary_islands.md")
CANARY_PLACE_ID = 130979  # Canary Islands Archipelago, ES
# Places that mean "Canary Islands" too: the main island and the ocean area around them.
EXTRA_PLACE_IDS = [8169, 108930]  # Tenerife Island, Northeastern Atlantic Ocean - Canary Islands
RECOMMENDED_MIN = 5

KEYWORDS = [
    "canary islands", "canarias", "tenerife", "gran canaria", "lanzarote", "fuerteventura",
    "la palma", "la gomera", "el hierro", "macaronesia", "spain", "north-east atlantic",
    "atlantic", "marine", "underwater", "scuba", "diving", "intertidal", "rockpool",
    "sponges", "anemones", "cnidaria", "hydrozoa", "jellyfish", "bryozoa", "tunicata",
    "annelida", "worms", "nemertea", "mollusca", "nudibranch", "seaslugs", "crustacea",
    "echinoderms", "fish", "seaweed", "algae", "shells",
]


def canary_place_ids():
    """The Canary Islands places and every place that contains them."""
    ids = {CANARY_PLACE_ID, *EXTRA_PLACE_IDS}
    data = ptj.get_json(f"{API_BASE}/places/{','.join(map(str, ids))}", {})
    for p in data["results"]:
        ids.update(p.get("ancestor_place_ids", []))
    return ids


def main():
    user_id = ptj.user_numeric_id()
    joined = ptj.joined_project_ids(user_id)
    total = ptj.get_json(ptj.OBSERVATIONS_URL, {"user_id": USER_ID, "place_id": CANARY_PLACE_ID,
                                                "per_page": 0})["total_results"]
    print(f"{USER_ID} has {total} observations in the Canary Islands; {len(joined)} projects joined")

    ptj.KEYWORDS = KEYWORDS  # search_candidates() reads this module-level list
    found = ptj.search_candidates(joined)
    covering = canary_place_ids()
    candidates = {pid: c for pid, c in found.items()
                  if c["members"] >= ptj.MIN_MEMBERS
                  and (not c["place_ids"] or covering & set(c["place_ids"]))}
    print(f"{len(found)} found, {len(candidates)} with 2+ members that can collect from the Canary Islands")

    ranked, failed = [], []
    for i, (pid, info) in enumerate(candidates.items(), 1):
        try:
            n = ptj.count_obs(pid, place_id=CANARY_PLACE_ID)
        except requests.RequestException as e:
            print(f"  ⚠️  project {pid} ({info['title']}): {e}")
            failed.append(pid)
            continue
        if n:
            ranked.append((pid, n))
        if i % 25 == 0:
            print(f"  {i}/{len(candidates)}")
        time.sleep(THROTTLE_S)
    ranked.sort(key=lambda r: (-r[1], candidates[r[0]]["title"].lower()))

    places = ptj.place_names((candidates[pid]["place_ids"] or [None])[0] for pid, _ in ranked)

    def table(rows):
        if not rows:
            return ["None."]
        return (["| Project | Area | Your Canary obs it covers |", "|---|---|--:|"]
                + [f"| {ptj.link(pid, candidates[pid])} | {ptj.area(candidates[pid], places)} | {n} |"
                   for pid, n in rows])

    placed = [r for r in ranked if candidates[r[0]]["place_ids"]]
    worldwide = [r for r in ranked if not candidates[r[0]]["place_ids"]]
    lines = [
        "# iNaturalist projects to join: Canary Islands\n",
        f"> One-off report from `scripts/projects_to_join_canary_islands.py` for `{USER_ID}`. "
        f"{total} of the observations are in the Canary Islands.\n",
        f"Checked **{len(candidates)}** collection projects with 2+ members that you haven't joined "
        f"and that can collect from the Canary Islands. **{len(ranked)}** would pick up at least one "
        f"of your Canary observations. You are already in **{len(joined)}** projects. Joining a "
        f"collection project changes none of your data.\n",
        "Projects with a **place rule** collect inside that area. Projects with **no place rule** "
        "collect their taxon from anywhere, whatever the title says, so they are listed apart. "
        "Projects often nest, so the counts overlap and shouldn't be added up.\n",
    ]
    if failed:
        lines.append(f"⚠️ **{len(failed)}** project(s) could not be counted and are missing. Rerun.\n")
    lines.append(f"## Place rule that includes the Canary Islands, {RECOMMENDED_MIN}+ of your observations\n")
    lines += table([r for r in placed if r[1] >= RECOMMENDED_MIN])
    lines.append(f"\n## Place rule that includes the Canary Islands, 1–{RECOMMENDED_MIN - 1} observations\n")
    lines += table([r for r in placed if r[1] < RECOMMENDED_MIN])
    lines.append("\n## Worldwide, no place rule\n")
    lines += table(worldwide)
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"Saved {len(ranked)} projects with a match → {os.path.normpath(OUTPUT_FILE)}")


if __name__ == "__main__":
    main()
