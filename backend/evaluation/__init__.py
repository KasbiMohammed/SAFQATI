"""AI evaluation framework (section 25.2).

Reproducible evaluation of the document-analysis pipeline against the
annotated gold dataset. Run after every model/prompt/pipeline change; results
are persisted in evaluation_runs.

Usage:
    cd backend
    DATABASE_URL=... python -m evaluation.run_evaluation

The gold dataset (30+ annotated CPS) is stored outside the public repo —
see evaluation/GOLD_DATASET.md for the expected format.
"""
