import os
import re

from .base import ProjectTypeHandler


class PythonProject(ProjectTypeHandler):
    name = "python"
    version_file = ""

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
        return None

    def set_version(self, rootdir: str, newversion: str) -> None:
        pass

    def get_app_name(self, rootdir: str, app: str = ".") -> str | None:
        return os.path.basename(rootdir)
