"""Automatic data profiling report (Lecture 9: ydata-profiling).

ydata-profiling needs an older pandas than Airflow 3.4, so run it in a
separate virtual environment:

    python3.12 -m venv .venv-profiling
    .venv-profiling/bin/pip install ydata-profiling "setuptools<81"
    .venv-profiling/bin/python docs/profiling.py

Output: docs/profile_report.html (open it in a browser).
"""
from pathlib import Path

import pandas as pd
from ydata_profiling import ProfileReport

ROOT = Path(__file__).resolve().parent.parent
df = pd.read_csv(ROOT / "data" / "clean_products.csv")
profile = ProfileReport(df, title="Europharma clean products - profiling report", explorative=True)
profile.to_file(ROOT / "docs" / "profile_report.html")
print("saved docs/profile_report.html")
