import os
import re

from .base import ProjectTypeHandler


class PythonProject(ProjectTypeHandler):
    name = "python"
    version_file = "pyproject.toml"

    def _find_project_field(
        self, filepath: str, field: str
    ) -> tuple[list[str], int | None, re.Match[str] | None]:
        with open(filepath, "r", encoding="utf-8") as file:
            lines = file.readlines()

        in_project_table = False
        pattern = re.compile(
            rf"""^(\s*{re.escape(field)}\s*=\s*)(["'])([^"']+)\2(\s*(?:#.*)?)(\r?\n?)$"""
        )
        for index, line in enumerate(lines):
            table = line.split("#", 1)[0].strip()
            if table.startswith("[") and table.endswith("]"):
                in_project_table = table == "[project]"
            if in_project_table:
                match = pattern.match(line)
                if match:
                    return lines, index, match
        return lines, None, None

    def get_version(self, rootdir: str) -> str | None:
        filepath = os.path.join(rootdir, self.version_file)
        _, _, match = self._find_project_field(filepath, "version")
        return match.group(3) if match else None

    def set_version(self, rootdir: str, newversion: str) -> None:
        filepath = os.path.join(rootdir, self.version_file)
        lines, index, match = self._find_project_field(filepath, "version")
        if index is None or match is None:
            raise ValueError(f"{filepath} must define a static [project].version")
        lines[index] = (
            f"{match.group(1)}{match.group(2)}{newversion}{match.group(2)}"
            f"{match.group(4)}{match.group(5)}"
        )
        with open(filepath, "w", encoding="utf-8") as file:
            file.writelines(lines)

    def get_app_name(self, rootdir: str, app: str = ".") -> str | None:
        filepath = os.path.join(rootdir, app, self.version_file)
        _, _, match = self._find_project_field(filepath, "name")
        return match.group(3).strip() if match else None
