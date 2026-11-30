#!/usr/bin/env python3
"""Size and sampling-design counts of the survey files, written to outputs/design_constants.json.

The paper quotes the number of records and variables in the two source files and the number of
sampling units and strata of the analytic sample. The counts are read here from the source files
themselves (metadata for the sizes; the design columns PSU.x and STRATA.x for the design), so each
number in the Data section has a file to point to. Read-only: the source files are not changed.
Run from the analysis folder; ARC_DATAVERSE names the Dataverse root.
"""
import json
import os
from pathlib import Path

import pyreadstat

DATAVERSE = Path(os.environ.get("ARC_DATAVERSE", "data/dataverse"))
RIS = DATAVERSE / "1. Population Based" / "Riskesdas"
SKI = RIS / "SKI 2023" / "Kombinasi data SKI 2023.sav"
R18 = RIS / "Riskesdas 2018" / "Individu_Riskesdas 2018_Final.sav"

out = {}
_, m = pyreadstat.read_sav(str(SKI), metadataonly=True)
out["ski_records"], out["ski_variables"] = m.number_rows, m.number_columns
_, m = pyreadstat.read_sav(str(R18), metadataonly=True)
out["riskesdas2018_records"], out["riskesdas2018_variables"] = m.number_rows, m.number_columns

df, _ = pyreadstat.read_sav(str(SKI), usecols=["PSU.x", "STRATA.x", "B4K7THN"])
old = df[df["B4K7THN"] >= 60]
out["psu_aged_60_plus"] = int(old.groupby(["STRATA.x", "PSU.x"]).ngroups)
out["strata_aged_60_plus"] = int(old["STRATA.x"].nunique())
per_stratum = old.groupby("STRATA.x")["PSU.x"].nunique()
out["single_unit_strata_aged_60_plus"] = int((per_stratum == 1).sum())

Path("outputs").mkdir(exist_ok=True)
Path("outputs/design_constants.json").write_text(json.dumps(out, indent=1))
print(out)
