import os

from .base import ProjectTypeHandler
from .flutter import FlutterProject
from .python import PythonProject
from .react import ReactProject

HANDLERS: list[ProjectTypeHandler] = [
    FlutterProject(),
    ReactProject(),
    PythonProject(),
]


IGNORED_DIRS = {
    ".git",
    ".dart_tool",
    ".vscode",
    "build",
    "dist",
    "node_modules",
    "packages",
    "__pycache__",
}


def _candidate_subdirs(rootdir: str) -> list[str]:
    return sorted(
        entry.name
        for entry in os.scandir(rootdir)
        if entry.is_dir() and not entry.name.startswith(".") and entry.name not in IGNORED_DIRS
    )


def detect_project_type(rootdir: str) -> ProjectTypeHandler:
    """Detect the project type by inspecting version files at repo root or immediate subdirs."""
    for handler in HANDLERS:
        if os.path.isfile(os.path.join(rootdir, handler.version_file)):
            return handler
    subdirs = _candidate_subdirs(rootdir)
    for handler in HANDLERS:
        if any(os.path.isfile(os.path.join(rootdir, d, handler.version_file)) for d in subdirs):
            return handler
    supported = ", ".join(h.name for h in HANDLERS)
    raise ValueError(f"Could not detect project type in {rootdir} (supported: {supported})")


def discover_apps(rootdir: str, handler: ProjectTypeHandler) -> list[str]:
    """Return ['.'] for single-app repos, or immediate subdirs containing the version file."""
    if os.path.isfile(os.path.join(rootdir, handler.version_file)):
        return ["."]
    return [
        d
        for d in _candidate_subdirs(rootdir)
        if os.path.isfile(os.path.join(rootdir, d, handler.version_file))
    ]


def get_handler(project_type: str) -> ProjectTypeHandler:
    """Return the handler for an explicit project type name."""
    for handler in HANDLERS:
        if handler.name == project_type.lower():
            return handler
    supported = ", ".join(h.name for h in HANDLERS)
    raise ValueError(f"Unsupported project type '{project_type}' (supported: {supported})")
