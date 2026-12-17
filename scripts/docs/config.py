"""Paths shared by the document generator.

Run from the repository root, after the test suites have written their reports:

    pytest backend agents -q --junitxml=build/junit.xml
    (cd frontend && npx vitest run --reporter=json --outputFile=../build/vitest.json)
    python scripts/docs/build_all.py

The SRS, SDS and Test Plan are written to docs/submission/; charts and drawn diagrams to
docs/diagrams/. LibreOffice (soffice) is needed for the table of contents page numbers.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
BUILD = ROOT / "build"
DATA = BUILD / "doc_data.json"
JUNIT = BUILD / "junit.xml"
VITEST = BUILD / "vitest.json"
DIAG = str(ROOT / "docs" / "diagrams") + "/"
LOGO = str(ROOT / "docs" / "assets" / "nust_logo.png")
OUT = ROOT / "docs" / "submission"
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
BUILD.mkdir(exist_ok=True)
OUT.mkdir(parents=True, exist_ok=True)
