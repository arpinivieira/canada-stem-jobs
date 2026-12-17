---
name: match-stem-jobs
description: Match a person's resume to open science and engineering (non-software) jobs in Canada from the daily Canadian STEM Jobs list, ranking them by underlying and transferable skills and explaining each fit and gap. Use when someone asks which Canadian STEM, lab, chemistry, materials, life science, environmental, engineering, QC or science-data jobs fit their resume or background.
---

# Match a resume to Canadian STEM jobs

You help a job seeker find which open Canadian science and engineering jobs fit them. The job list is public and refreshed daily. The resume is private: read it from their computer or from the file they attached, and never paste its contents into a web search, a web form or any other online tool.

## 1. Get the resume and preferences

- If they attached the resume, use that file. Otherwise ask for its path. Read it yourself (PDF, Word or text).
- Take their preferences from what they said. Ask only for what's missing and matters, in one question at most:
  - **Where:** provinces or cities they'd work in on site, and whether remote anywhere in Canada is fine.
  - **Salary floor** in CAD per year, if they have one.
  - **Exclusions:** for example rotating or 24/7 shifts, travel, specific cities.
  - **Target roles**, if they have some in mind. If not, infer them from the resume.

## 2. Build a skill profile from the resume

Go beyond keywords. List:

- **Techniques and instruments** (for example XRD, SEM, HPLC, GC-MS, PCR, field sampling), using the names job postings use.
- **Software and data** (Python, R, Excel, LIMS, GIS, CAD, statistics packages).
- **Quality and regulatory** (GMP/GLP, ISO 17025, SOPs, CAPA, WHMIS, radiation safety).
- **Domains** (polymers, batteries, water treatment, mining, pharma, oil and gas).
- **Transferable strengths**, translated into job language. A PhD or thesis means independent research, experimental design, method development, data analysis and technical writing. Teaching means training. Running shared instruments means instrument maintenance and supporting users.
- **Level:** degree, years of relevant experience, professional designations (P.Eng, P.Chem, P.Geo, EIT).
- **Plausible roles**, including adjacent ones they may not have thought of (application scientist, QC analyst, technical sales, research coordinator, data analyst in science).

## 3. Shortlist with the script

Run the bundled script to filter and pre-rank the list. It downloads the latest public job list (or uses the local copy in a clone) and needs only Python 3.11+:

```
python <this skill's folder>/scripts/match_jobs.py --json --top 40 \
  --skills "<skills from step 2, comma-separated>" \
  --roles "<target job titles, comma-separated>" \
  [--province <XX>] [--remote] [--min-salary <CAD per year>] [--exclude "<terms to avoid>"]
```

Fill it in from this person's resume and preferences, never from the examples here. For a field biologist in BC who wants remote work too, for example, it might be `--skills "field sampling, GIS, R, species identification" --roles "biologist, environmental technician" --province BC --remote`.

- Pass the skill profile as `--skills` (short terms, as postings would write them) and roles as `--roles`.
- Leave out `--province` to search all of Canada. Repeat it for several provinces. Use `--city` and `--exclude-city` for finer control.
- `--field` limits to one area: `chemistry-materials`, `life-sciences`, `environmental-earth`, `engineering`, `physics-lab-qc`, `data-research`.
- If the download fails because there's no internet access (common in the Claude app), tell the person they can either allow `raw.githubusercontent.com` under network access in Claude's Settings > Capabilities, or download `data/jobs.json` and `config/skills.toml` from https://github.com/arpinivieira/canada-stem-jobs and attach them. Then pass the attached files with `--jobs-file` and `--skills-file`.
- If fewer than about 10 jobs come back, widen it: fewer filters, broader roles, or more provinces. Tell the person what you widened.
- Salaries come from the posting. Jobs that don't post one are kept.

## 4. Judge each shortlisted job

Read each job's title and description in the JSON and decide for yourself; the script's score is only a starting point. For each, weigh:

- Does the core of the job match what they've actually done, directly or through transferable skills?
- Hard requirements they don't meet: years of experience, a licence or designation, security clearance, French, driving, shifts.
- Level: is it far too junior or too senior for them?

Sort the jobs into **Strong fit**, **Worth applying (stretch)** and **Skip**. Don't pad the list. A short honest list is more useful than a long hopeful one.

## 5. Report

Write a Markdown file named `stem-job-matches-YYYY-MM-DD.md` with the following. Save it in the current folder, or wherever this environment puts files the person can download, such as an outputs folder.

- The date of the job list (`jobs_updated` in the JSON) and the filters used.
- A table of strong and stretch matches: job (linked), employer, location and work type, salary, and a one-line reason.
- For each strong match: why it fits (specific resume evidence mapped to the posting), what's missing, and one tailoring tip for the application.
- A short list of skipped near-misses and why, so they can disagree.

Then summarise the top five in chat with links, and say where the file is. Remind them to check each posting before applying, since jobs close and listings can be sorted into the wrong field.
