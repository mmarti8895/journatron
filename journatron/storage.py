from __future__ import annotations

import re
import shutil
from pathlib import Path

from journatron.models import make_id


_SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")


def sanitize_filename(name: str) -> str:
    candidate = Path(name).name.strip() or "artifact.log"
    sanitized = _SAFE_NAME.sub("_", candidate).strip("._")
    return sanitized or "artifact.log"


class ArtifactStorage:
    def __init__(self, cases_dir: Path):
        self.cases_dir = cases_dir
        self.cases_dir.mkdir(parents=True, exist_ok=True)

    def case_dir(self, case_id: str) -> Path:
        return self.cases_dir / case_id

    def artifact_dir(self, case_id: str) -> Path:
        path = self.case_dir(case_id) / "artifacts"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def case_storage_path(self, case_id: str) -> Path:
        path = self.case_dir(case_id)
        path.mkdir(parents=True, exist_ok=True)
        return path

    def save_artifact(self, case_id: str, filename: str, content: bytes) -> tuple[str, Path]:
        artifact_id = make_id("artifact")
        target_dir = self.artifact_dir(case_id)
        target = target_dir / f"{artifact_id}_{sanitize_filename(filename)}"
        resolved_target = target.resolve()
        resolved_dir = target_dir.resolve()
        resolved_target.relative_to(resolved_dir)
        target.write_bytes(content)
        return artifact_id, target

    def delete_case(self, case_id: str) -> None:
        shutil.rmtree(self.case_dir(case_id), ignore_errors=True)
