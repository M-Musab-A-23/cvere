"""Fairness monitoring (M9).

`self_id` holds the candidate's voluntary answers, `metrics` the pure statistics and `report`
turns a job's pipeline into the aggregate report admins see. Nothing in agents/ or in the
scoring, ranking, interview or decision code imports this package or the DemographicResponse
model (backend/tests/test_fairness_isolation.py).
"""
