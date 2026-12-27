from abc import ABC, abstractmethod


class ProjectTypeHandler(ABC):
    name: str
    version_file: str

    @abstractmethod
    def get_version(self, rootdir: str) -> str | None:
        """Return the project's current semver string, or None."""

    @abstractmethod
    def set_version(self, rootdir: str, newversion: str) -> None:
        """Write the new version string into the project's version file."""

    @abstractmethod
    def get_app_name(self, rootdir: str, app: str = ".") -> str | None:
        """Return the app name from the project's version/manifest file, or None."""
