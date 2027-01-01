# repo-scripts
A set of scripts to work with my repos

`01_new_version.py` prompts for the project type: Flutter, React, or Python.
Python projects must define a static `version` in the `[project]` table of
`pyproject.toml`. If the release script cannot read a project version, it uses
a semantic version suffix from a branch named `<app>_<semver>` or prompts for
the version when the branch name does not provide one.

`02_release.py` detects Python projects from `pyproject.toml`. If it cannot
detect a project type, it prompts the user to select Flutter, React, or Python
by its number in a menu. Its `-t` option continues to select the release
operation (`release` or `test`); Python projects skip Flutter/React builds and
APK deployment. Python package building/publishing is not performed by this
script.
