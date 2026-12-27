import os
from packaging.version import Version

from .base import ProjectTypeHandler


class FlutterProject(ProjectTypeHandler):
    name = "flutter"
    version_file = "pubspec.yaml"

    def _read_version_field(self, filepath: str) -> str:
        with open(filepath, "r") as file:
            for line in file:
                if line.lstrip().startswith("#"):
                    continue
                if "version" in line and ":" in line:
                    _, value = line.split(":", 1)
                    return value.strip()
        return ""

    def _write_version_field(self, filepath: str, value: str) -> None:
        with open(filepath, "r") as file:
            lines = file.readlines()
        with open(filepath, "w") as file:
            for line in lines:
                if not line.lstrip().startswith("#") and "version" in line and ":" in line:
                    key, _ = line.split(":", 1)
                    file.write(f"{key}: {value}\n")
                else:
                    file.write(line)

    def get_version(self, rootdir: str, apps: list[str]) -> str | None:
        versions = []
        for app in apps:
            filepath = os.path.join(rootdir, app, self.version_file)
            version_full = self._read_version_field(filepath)
            if version_full:
                versions.append(version_full.split("+")[0].strip())
        return max(versions, key=Version) if versions else None

    def set_version(self, rootdir: str, apps: list[str], newversion: str) -> None:
        for app in apps:
            filepath = os.path.join(rootdir, app, self.version_file)
            old_version_string = self._read_version_field(filepath)
            old_build_number = 1
            if "+" in old_version_string:
                old_build_number = int(old_version_string.split("+")[1])
            self._write_version_field(filepath, f"{newversion}+{old_build_number + 1}")

    def get_app_name(self, rootdir: str, app: str = ".") -> str | None:
        filepath = os.path.join(rootdir, app, self.version_file)
        with open(filepath, "r") as file:
            for line in file:
                if line.lstrip().startswith("#"):
                    continue
                if line.startswith("name:") and ":" in line:
                    _, value = line.split(":", 1)
                    return value.strip().strip('"').strip("'") or None
        return None
