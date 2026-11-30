# Functional Dependency Among Indonesians Aged 60 and Over

ARC Working Paper No. 46, version 1 (29 November 2026). ARC Research Center, Aging Chronic Disease. ARC Working Papers, Volume 1, Issue 3 (Mothers, children and older people).

- Paper page: https://arcinstitute.or.id/working-papers/46/
- Version 1 PDF: attached to the release [v1](https://github.com/arc-idn/wp-046-functional-dependency-adl-ski-2023/releases/tag/v1) (ARC-WP-046-v1.pdf)
- Licences: paper text and tables CC BY 4.0 (`LICENSE-text`), code MIT (`LICENSE`)

## The question

As Indonesia ages, the number of older people who need another person’s help with daily activities determines how much long-term care Indonesia must organise and finance. Claims data and household disability surveys describe care use and difficulty with functioning but rarely measure dependency, diagnosed conditions, care seeking and caregiving in the same people. The analysis measured functional dependency among Indonesians aged 60 and over and examined how dependency relates to diagnosed conditions, care seeking, informal care, place and social position.

<details><summary>Abstract</summary>

Background. As Indonesia ages, the number of older people who need another person’s help with daily activities determines how much long-term care Indonesia must organise and finance. Claims data and household disability surveys describe care use and difficulty with functioning but rarely measure dependency, diagnosed conditions, care seeking and caregiving in the same people. The analysis measured functional dependency among Indonesians aged 60 and over and examined how dependency relates to diagnosed conditions, care seeking, informal care, place and social position.

Methods. In the Indonesia Health Survey 2023 (Survei Kesehatan Indonesia, SKI 2023), 97,339 respondents aged 60 and over answered all ten Barthel Index items, representing 31.2 million older Indonesians after weighting. Dependency was defined as a Barthel score below 80 out of 100. Survey-weighted estimates with design-based confidence intervals described dependency by age, sex, residence, education, health coverage, household structure and province. The estimates compared dependency with Washington Group disability items, seven diagnosed conditions, care-seeking indicators and the primary caregiver of the severely dependent. Riskesdas 2018 supplied a second wave. The estimates reproduced 145 published figures before any result was reported.

Findings. Dependency affected 5.02 per cent of older Indonesians, about 1.6 million people, and 1.77 per cent were severely or totally dependent. Dependency rose from 3.02 per cent at ages 60 to 69 to 27.84 per cent at ages 90 and over. Among people diagnosed with stroke, the dependency share was 37.61 per cent, 7.5 times the population figure, vs a ratio of only 1.51 for hypertension, the commonest diagnosis. Among people diagnosed with hypertension, 48.49 per cent of independent people returned for review vs 42.08 per cent of totally dependent people, while household inpatient admission rose from 2.91 to 4.60 per cent. Close family cared for 80.82 per cent of the severely and totally dependent, and 4.65 per cent, a weighted 25,726 people, had no carer. The Washington Group items and Barthel Index identified overlapping but different groups, with both instruments flagging only 20.9 per cent of people flagged by either. Dependency was 7.92 per cent among people with no schooling vs 3.59 per cent among people with a diploma. The apparent rise in independence from 74.25 per cent in 2018 to 94.98 per cent in 2023 was 20.73 percentage points as published and 0.87 points under one band rule.

Interpretation. Dependency is concentrated at the oldest ages and among people with stroke, while most variation lies between individuals and not between places. Care seeking falls as dependency deepens, even among people whose diagnosis calls for review. People with no carer are less educated, more often rural and more often without health coverage. A long-term-care benefit therefore has to build on family care and very little formal provision. The published change in independence between 2018 and 2023 reflects a change in the scoring threshold rather than a change in older people’s function. The cross-sectional design supports association and cannot establish causal order.

</details>

## This repository is the paper

This working paper is published as an open repository. Its text, the code that produces every number in it, and the aggregate tables that passed a disclosure check are here, so anyone can read, rerun, question and improve the analysis. Contributions take the place of peer review: open an issue to report an error or ask a question, or open a pull request with a correction. An ARC editor reviews and merges, and a merged contribution makes its author a co-author of the next version. Each tagged release `vK` is version K of the paper on the ARC website. See `CONTRIBUTING.md`.

## What is in the repository

| Folder | Contents |
|---|---|
| `paper/` | The Quarto source of the paper: `Functional_Dependency_SKI2023.qmd` with its chapters in `paper/sections/`, `_quarto.yml` and the reference list. The links `paper/py` point to the code it runs. |
| `code/` | The analysis code (8 scripts in Python, with the style files of the render; 13 files in all). |
| `outputs/` | Empty in version 1: no table of this analysis passed the disclosure check below; the withheld tables are listed there. |
| `.env.example` | The names of the environment variables the code reads (paths and database settings). |

Paths to local folders and names of ARC machines in comments of the code and of the Quarto source were replaced by placeholders or environment variables; the analysis itself is unchanged.

**Not in the repository:** the restricted microdata and every file derived from individual records; 68 tables that did not pass the disclosure check (listed below); figure images, which the render draws again; workbooks that combine many tables; map boundary files; and internal working notes.

## Data access

**Indonesia Health Survey 2023 (SKI 2023) and Riskesdas (restricted).** The survey microdata are released by the Ministry of Health's Health Policy Agency (BKPK) on request through its data service (https://layanandata.kemkes.go.id), under the Ministry's terms of use. No row of the survey files is in this repository.

## How to reproduce the paper

1. Obtain the data through the route above. Keep the files outside this repository, or under `data/`, which git ignores.
2. Install Quarto (1.4 or later); Python 3 with the modules the scripts import (`IPython`, `cycler`, `geopandas`, `matplotlib`, `matplotlib_inline`, `numpy`, `pandas`, `pymupdf`, `pyreadstat`).
3. Copy `.env.example` to `.env` in the repository folder (or export the variables) and fill in the values; `ARC_DATAVERSE` points to the folder that holds the data files.
4. Render the paper from the `paper/` folder: `cd paper && quarto render Functional_Dependency_SKI2023.qmd`. The header comment of `Functional_Dependency_SKI2023.qmd` describes the order of the steps. The render writes the tables behind the exhibits to `paper/outputs/`, which git ignores.
5. Compare the result with the version 1 PDF and with the tables in `outputs/`. If a number differs, open an issue.

On Windows, git may check out the folder links in `paper/` (`paper/py`) as small text files; copy the folders of the same name from `code/` into `paper/` instead.

**Round 3 suppression.** The published edition carries further suppression from the third independent disclosure review (29 November 2026) that the paper source does not make by itself: cells withheld so that a small cell cannot be recovered by subtraction, groups merged, sentences reworded, and figure bars and labels removed. After every render, `paper/disclosure/round3/apply_round3.py` applies these edits to the rendered page, before the disclosure gate (`paper/_quarto.yml`). A rerun reproduces the published exhibits only through these steps. The step fails closed: if the rerun's page no longer matches the page the suppression was written for, the render stops and the page is renamed `<name>.NOT-FOR-PUBLICATION.html`. Nothing from a rerun is republished without that review: compare the page with the published version at https://arcinstitute.or.id/working-papers/46/ and update the suppression first.

## Disclosure control in the code

No count of people under 10 may reach the paper, and the code enforces the rule each time
the paper is rendered, not only in this version:

- `paper/disclosure/gate.py` runs after every render (post-render step in `paper/_quarto.yml`). In every table it
  writes a count under 10 as `<10`, a value computed from it as `n<10`, and a further cell as `withheld` where a total
  or another printed number would reveal the hidden count by subtraction; it then stops the render with an error when a
  count under 10 is still written in the text or in a figure label. The phrases it accepts (proportions, category labels,
  definitions) are listed in `paper/disclosure/allow.json`;
- `.github/workflows/disclosure.yml` runs the same gate on every push and pull request (`gate.py --tree .`).

The gate needs Python 3 with `beautifulsoup4` (`pip install -r paper/disclosure/requirements.txt`).

## Disclosure check of the tables

Every table of the analysis was checked before it entered `outputs/`, and anything the check could not verify was left out. A table is kept only when it holds aggregates, with no row-level or person-level column; when every row that carries a number also carries the raw number of people it describes and that number is 10 or more; when every count cell is 10 or more; when no share implies a group of fewer than 10 people; and when no cell can be recovered by subtracting it from a total or from another published number of the paper or of another table.

<details><summary>Tables available on request under the data owner's terms (68)</summary>

These tables were withheld because the check could not verify them; they are available on request under the data owner's terms (partnership@arcinstitute.or.id).

- `geo/provinces.csv`
- `narrative_numbers.csv`
- `results_band_frames.csv`
- `results_band_overall.csv`
- `results_by_age.csv`
- `results_by_age_sex.csv`
- `results_by_edu.csv`
- `results_by_hhtype.csv`
- `results_by_insurance.csv`
- `results_by_marital.csv`
- `results_by_sex.csv`
- `results_by_urban.csv`
- `results_by_work.csv`
- `results_caregiver.csv`
- `results_carer_by_age.csv`
- `results_carer_by_edu.csv`
- `results_carer_by_hhtype.csv`
- `results_carer_by_insurance.csv`
- `results_carer_by_sex.csv`
- `results_carer_by_urban.csv`
- `results_case_definitions.csv`
- `results_concentration_curve.csv`
- `results_dependency_by_ncd_count.csv`
- `results_disability_services.csv`
- `results_disease_control_by_band.csv`
- `results_district.csv`
- `results_ecological_check.csv`
- `results_edu_urban.csv`
- `results_equity_ci.csv`
- `results_household_base.csv`
- `results_household_facility_by_band.csv`
- `results_infectious.csv`
- `results_instrument_agreement.csv`
- `results_instrument_coverage.csv`
- `results_insurance_profile.csv`
- `results_internal_consistency.csv`
- `results_item_by_band.csv`
- `results_item_nonresponse.csv`
- `results_item_responses.csv`
- `results_items.csv`
- `results_n_adl.csv`
- `results_ncd_by_band.csv`
- `results_ncd_count.csv`
- `results_ncd_prevalence.csv`
- `results_no_workingage_by_band.csv`
- `results_nocarer_by_band.csv`
- `results_nocarer_profile.csv`
- `results_province.csv`
- `results_province_extremes.csv`
- `results_province_mapping.csv`
- `results_roster_crosswalk.csv`
- `results_score_distribution.csv`
- `results_score_summary.csv`
- `results_sensitivity.csv`
- `results_srq_by_band.csv`
- `results_srq_score_by_band.csv`
- `results_subpop_profiles.csv`
- `results_table1.csv`
- `results_travel_time_by_band.csv`
- `results_utilisation_by_band.csv`
- `results_variance_partition.csv`
- `results_wg_by_age.csv`
- `results_wg_domains.csv`
- `results_wg_vs_band.csv`
- `sample_flow.csv`
- `waves/dispersion_by_wave.csv`
- `waves/indicator_wave_coverage.csv`
- `waves/synthetic_cohort.csv`

</details>

## How to cite

ARC Research Center, Aging Chronic Disease (2026). *Functional Dependency Among Indonesians Aged 60 and Over* (ARC Working Paper No. 46, version 1). ARC Institute. https://arcinstitute.or.id/working-papers/46/

`CITATION.cff` holds the same reference in a form GitHub and reference managers read.

## Licences

The code in `code/` is released under the MIT licence (`LICENSE`). The paper text in `paper/` and the tables in `outputs/` are released under the Creative Commons Attribution 4.0 International licence (`LICENSE-text`). The data themselves belong to their owners and are not covered by either licence.
