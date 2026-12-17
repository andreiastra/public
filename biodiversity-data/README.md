# Biodiversity data

Scripts, reports and notes for working with my wildlife records through public biodiversity APIs. The focus is underwater (marine) observations in **Ireland**.

| Folder | What it is |
|---|---|
| [`iNaturalist/`](iNaturalist) | Pipelines and generated reports built on the [iNaturalist API](https://api.inaturalist.org/v1/docs/) for user [`andreiastra`](https://www.inaturalist.org/people/andreiastra): dive-site ratings, rarity, life-list and gap-analysis reports. Start with [`iNaturalist/README.md`](iNaturalist/README.md). |
| [`GBIF/`](GBIF) | Notes and scripts for exploring the [GBIF API](https://techdocs.gbif.org/en/openapi/). GBIF holds the research-grade subset of the iNaturalist records, so it is a second view of the same data; [how the two differ](GBIF/scripts/README.md#how-gbif-differs-from-inaturalist). Start with [`GBIF/README.md`](GBIF/README.md). |
| [`GloBI/`](GloBI) | Notes and reports for [GloBI](https://www.globalbioticinteractions.org/) (Global Biotic Interactions), which indexes species interactions (predation, parasitism and so on) from iNaturalist observations that carry a taxon-linked observation field. It has no scripts yet. Start with [`GloBI/README.md`](GloBI/README.md). |

## Shared setup

The script folders (`iNaturalist/` and `GBIF/`) use one virtual environment at `biodiversity-data/.venv` (git-ignored). Its dependencies are listed in [`requirements.txt`](requirements.txt).

```bash
cd /Users/astra/github/public/biodiversity-data
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Run each script from its own folder, using `../.venv/bin/python` (or `source ../.venv/bin/activate` for the session):

```bash
cd iNaturalist && ../.venv/bin/python scripts/run_all.py
cd GBIF && ../.venv/bin/python scripts/fetch_occurrences.py --country IE
```

The venv stores absolute paths. If you move this folder, delete `.venv` and create it again with the commands above.

## Conventions

- Reports under `iNaturalist/reports/` and `GBIF/reports/` are generated. Regenerate them rather than editing them by hand.
- `iNaturalist/` and `GBIF/` have the same layout: `scripts/` for the generators and `reports/` for their output, each with its own README, and a `run_all.py` that regenerates everything with one download.
- Downloaded API data is cached in each folder's `scripts/.cache/`, which is git-ignored. These files are snapshots and go stale, so re-run the fetch script instead of reading an old copy.

## ORCID

[ORCID](https://orcid.org) gives a person a permanent identifier that stays the same if the name changes or is spelled differently. Mine is [0009-0008-8643-0031](https://orcid.org/0009-0008-8643-0031) (created 2026-11-19, email verified, name `Andrei Astrakharchik`).

**Why it matters here.** The GBIF records are matched by the name string `Andre Astra`, which differs from the ORCID name and could clash with another person of the same name. GBIF has a field for a proper identifier, `recordedByIDs`. iNaturalist fills it from the ORCID on the user's profile and also fills `identifiedByIDs` for identifications ([community explanation](https://forum.inaturalist.org/t/question-on-orcid-ids-and-exports-to-gbif/32061)).

**How it is linked.** Connect ORCID on iNaturalist (Settings, Applications, Connected Accounts, ORCID, Connect). GBIF picks it up the next time it re-reads iNaturalist. GBIF can then be searched by ORCID instead of by name:

```bash
curl -s "https://api.gbif.org/v1/occurrence/search?recordedByID=https://orcid.org/0009-0008-8643-0031&limit=0"
```

**What it does not do.** The ORCID attributes records to me. It does not create paper citations: [`GBIF/reports/citations.md`](GBIF/reports/citations.md) still works per dataset and per taxon, and the ORCID is useful there only for finding papers by hand. The GBIF scripts still select records with `RECORDED_BY` in [`GBIF/scripts/config.py`](GBIF/scripts/config.py).
