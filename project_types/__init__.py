import os

from .base import ProjectTypeHandler
from .flutter import FlutterProject
from .react import ReactProject

HANDLERS: list[ProjectTypeHandler] = [
    FlutterProject(),
    ReactProject(),
]


def detect_project_type(rootdir: str, apps: list[str]) -> ProjectTypeHandler:
    """Detect the project type by inspecting version files in apps or repo root."""
    search_dirs = [os.path.join(rootdir, app) for app in apps] + [rootdir]
    for handler in HANDLERS:
        if any(os.path.isfile(os.path.join(d, handler.version_file)) for d in search_dirs):
            return handler
    supported = ", ".join(h.name for h in HANDLERS)
    raise ValueError(f"Could not detect project type in {rootdir} (supported: {supported})")


def get_handler(project_type: str) -> ProjectTypeHandler:
    """Return the handler for an explicit project type name."""
    for handler in HANDLERS:
        if handler.name == project_type.lower():
            return handler
    supported = ", ".join(h.name for h in HANDLERS)
    raise ValueError(f"Unsupported project type '{project_type}' (supported: {supported})")
