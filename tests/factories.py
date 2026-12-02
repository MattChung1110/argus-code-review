import shutil
from pathlib import Path

from codereview.models import Finding, Severity

FIXTURES = Path(__file__).parent / "fixtures"


def make(**overrides) -> Finding:
    base = dict(
        rule_id="B608", source="bandit", category="security", severity=Severity.HIGH,
        title="SQL 注入", message="m", file_path="app/db.py", line_start=5, line_end=5,
        snippet="cur.execute(q % x)", symbol="app.db.get_user",
    )
    base.update(overrides)
    return Finding(**base)


def apply_v2(project: Path) -> None:
    shutil.copytree(FIXTURES / "sample_project_v2", project, dirs_exist_ok=True)
