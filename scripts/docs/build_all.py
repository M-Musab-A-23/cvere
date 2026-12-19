"""Rebuild the data, charts, diagrams and the three Word documents (see config.py)."""

import runpy

import config  # noqa: F401

for step in ("data", "ucdiag", "classdiag", "charts", "drawn", "md_export", "srs_doc", "sds_doc", "tp_doc"):
    print("==", step)
    runpy.run_path(str(config.HERE / f"{step}.py"), run_name="__main__")
