# How to create a GBIF run report

A GBIF run report is the dated write-up in [`../reports/runs/`](../reports/runs), for example [`2026-12-17.md`](../reports/runs/2026-12-17.md). It records how a full run went and what changed in the reports since the last one. It is written by hand from the numbers below. Nothing generates it.

The iNaturalist folder has the same kind of report and its own procedure: [`iNaturalist/scripts/RUN_REPORT.md`](../../iNaturalist/scripts/RUN_REPORT.md). Run both on the same day. `sync_status.py` and `underwater_ireland.py` read iNaturalist as well as GBIF, so their numbers depend on the state of iNaturalist at the time of the run.

## 1. Keep the baseline

The report compares the new reports with the **last committed** ones, so don't commit before you have the numbers. Check what the baseline is:

```bash
git status --short reports      # should be clean, or only contain the last run's files
git log -1 --format='%h %cs %s' -- reports/gbif_summary.md
```

If the reports have uncommitted changes from an earlier run, commit or discard them first. Otherwise the comparison mixes two runs.

## 2. Run everything

From `GBIF/`:

```bash
{ time ../.venv/bin/python scripts/run_all.py; } > /tmp/gbif_run_all.log 2>&1; echo "exit=$?"
```

`run_all.py` downloads the occurrences once, then runs the five report scripts. It does not run `cork_underwater.py`, which uses live counts and is run on its own. It prints no per-step times, so the `time` wrapper gives the total only. A failing script doesn't stop the run: failures are listed at the end under `FAILED:` and the exit code is 1.

From the log, record:
- the exit code, and whether the last line is `All reports written.`,
- the number of occurrences (`Saved N occurrences`),
- the total time,
- how many species profiles were fetched, which tells you how much came from the cache (`Checking the marine flag of N of M species`, `Fetching species profiles for N of M species`).

```bash
grep -E "Saved|Fetching species|Checking the marine|FAILED|All reports written|total$|real" /tmp/gbif_run_all.log
```

## 3. Get the before and after numbers

Every report prints its totals in a header line. Compare the committed version with the new one:

```bash
for f in gbif_summary sync_status underwater_ireland lough_hyne_species citations; do
  echo "--- $f"
  git diff -U0 -- reports/$f.md | grep -E '^[-+](\*\*[0-9]|The \[iNaturalist Research|Peer reviewed|GBIF.s literature)' | cut -c1-200
done
```

`-` lines are before, `+` lines are after. Fill in the summary table with Before and After for each metric. Include the metrics that didn't change, so a reader can see they were checked.

`cork_underwater.md` is not part of the run. Leave it out unless you ran it.

## 4. Find out why the numbers moved

Totals alone don't say what happened. Check these causes.

**Records that reached GBIF.** The occurrences came from a single download, kept in `scripts/.cache/occurrences.json`. The occurrence total in `gbif_summary.md` should equal GBIF's own count for your name and for your ORCID. Both should return the same number. If they differ, say so:

```bash
B=https://api.gbif.org/v1
D=50c9509d-22c7-4a22-a47d-8c48425ef4a7
curl -s "$B/occurrence/search?recordedBy=Andre%20Astra&datasetKey=$D&limit=0" | python3 -c "import sys,json; print('recordedBy    :', json.load(sys.stdin)['count'])"
curl -s "$B/occurrence/search?recordedByID=https://orcid.org/0009-0008-8643-0031&limit=0" | python3 -c "import sys,json; print('recordedByID  :', json.load(sys.stdin)['count'])"
```

**Observations not yet on GBIF.** `sync_status.md` lists research-grade observations that GBIF doesn't have yet. GBIF re-reads iNaturalist every few days, so recent ones are normally waiting. Check how old they are by their update date on iNaturalist. An old date is more worth a note than a recent one:

```bash
../.venv/bin/python - <<'EOF'
import collections, re
text = open("reports/sync_status.md").read().split("## On GBIF, no longer")[0]
rows = [re.match(r"\| \[(\d+)\].*\| (\d{4}-\d{2}-\d{2}) \| (\d{4}-\d{2}-\d{2}) \|$", l) for l in text.splitlines()]
rows = [m for m in rows if m]
print("rows:", len(rows))
print("by updated month:", dict(sorted(collections.Counter(m.group(3)[:7] for m in rows).items())))
print("oldest updated:", min(m.group(3) for m in rows), "| newest:", max(m.group(3) for m in rows))
EOF
```

Compare the oldest date with the "Latest GBIF interpretation" date in the header. If an observation was updated before GBIF's latest interpretation and is still missing, GBIF may have a reason for leaving it out. State that you did not find it, if you did not.

The second table in `sync_status.md` ("On GBIF, no longer research grade") lists records that GBIF drops on its next sync. Report how many.

**Underwater totals.** `underwater_ireland.md` uses the same data set as the iNaturalist `underwater_ireland.md`. Its "underwater observations on iNaturalist" total should equal the iNaturalist total plus the observations with an obscured location. If it doesn't, find out why before you report it.

**Lough Hyne.** `lough_hyne_species.md` covers every recorder, so its totals move even when you upload nothing. Report the change in species and records, and separately the change in your own photos (the "of them yours" figure).

**Citations.** `citations.md` is dataset-wide, so its paper and download counts rise on every run. Report that they moved, but don't explain it. What deserves a sentence:
- the number of your records cited by occurrence key (0 so far),
- the number of papers that mention your species,
- any large drop in a total that normally only grows. The index-wide count of cited occurrence keys went down between 2026-12-01 and 2026-12-17, which is worth a "To check" line if it happens again.

## 5. Write the report

Copy the latest file in [`../reports/runs/`](../reports/runs) to `YYYY-MM-DD.md` and replace the numbers. Keep this order:

1. **The run**: command, result, occurrences downloaded, total time, the reports written, and anything that differed in how it ran (for example how much came from the cache).
2. **What changed in the reports**: one row per metric, with Before and After.
3. **Reading the changes**: what the numbers mean. Lead with the change the reader cares about most. For this project that is how many of your records reached GBIF.
4. **To check**: anything you did not verify, said plainly, and uncommitted files.

Then add a row for a new kind of file to the catalog in [`../reports/README.md`](../reports/README.md) only if the `runs/` row doesn't already cover it.

## Checks before you finish

- Every number came from a command above, not from memory. State anything inferred as inferred.
- The occurrence total matches GBIF's own count, or the difference is explained.
- The iNaturalist run report for the same day is linked from this one, and this one from it.
- The "To check" list says what you did not look at, even if it is long.
