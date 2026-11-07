"""Keep pytest temporary databases inside a fresh, verified workspace directory."""
from pathlib import Path
from uuid import uuid4

def pytest_configure(config):
    if config.option.basetemp is None:
        parent=(Path(__file__).resolve().parents[1]/'test-results').resolve()
        candidate=(parent/('unit-'+str(uuid4()))).resolve()
        assert candidate.is_relative_to(parent) and not candidate.exists()
        config.option.basetemp=str(candidate)
