from abc import ABC, abstractmethod


class ProjectTypeHandler(ABC):
    name: str
    version_file: str

    @abstractmethod
    def get_version(self, rootdir: str, apps: list[str]) -> str | None:
        """Return the highest current semver string across the given apps, or None."""

    @abstractmethod
    def set_version(self, rootdir: str, apps: list[str], newversion: str) -> None:
        """Write the new version string into each app's version file."""

    @abstractmethod
    def get_app_name(self, rootdir: str, app: str = ".") -> str | None:
        """Return the app name from the project's version/manifest file, or None."""
