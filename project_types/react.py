import json
import os

from .base import ProjectTypeHandler


class ReactProject(ProjectTypeHandler):
    name = "react"
    version_file = "package.json"

    def get_version(self, rootdir: str) -> str | None:
        filepath = os.path.join(rootdir, self.version_file)
        with open(filepath, "r") as file:
            data = json.load(file)
        version = data.get("version")
        return version.strip() if version else None

    def set_version(self, rootdir: str, newversion: str) -> None:
        filepath = os.path.join(rootdir, self.version_file)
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
