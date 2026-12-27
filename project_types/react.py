import json
import os
from packaging.version import Version

from .base import ProjectTypeHandler


class ReactProject(ProjectTypeHandler):
    name = "react"
    version_file = "package.json"

    def get_version(self, rootdir: str, apps: list[str]) -> str | None:
        versions = []
        for app in apps:
            filepath = os.path.join(rootdir, app, self.version_file)
            with open(filepath, "r") as file:
                data = json.load(file)
            version = data.get("version")
            if version:
                versions.append(version.strip())
        return max(versions, key=Version) if versions else None

    def set_version(self, rootdir: str, apps: list[str], newversion: str) -> None:
        for app in apps:
            filepath = os.path.join(rootdir, app, self.version_file)
            with open(filepath, "r") as file:
                data = json.load(file)
            data["version"] = newversion
            with open(filepath, "w") as file:
                json.dump(data, file, indent=2)
                file.write("\n")

    def get_app_name(self, rootdir: str, app: str = ".") -> str | None:
        filepath = os.path.join(rootdir, app, self.version_file)
        with open(filepath, "r") as file:
            data = json.load(file)
        name = data.get("name")
        return name.strip() if name else None
