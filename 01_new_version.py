import os
import sys
import subprocess
import sys
import re
from project_types import get_handler

reltype = ""
hostingsite = ""
rootdir = ""


def is_semver(version):
    """Return whether version is a numeric MAJOR.MINOR.PATCH version."""
    return (
        re.fullmatch(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", version) is not None
    )


def create_or_switch_branch(newversion, oldversion):
    """Create a new branch"""
    subprocess.check_output(["git", "checkout", oldversion])
    subprocess.check_output(["git", "pull"])
    subprocess.check_output(["git", "checkout", "-b", newversion, oldversion])
    print(f"Created and switched to new branch: {newversion}")


def get_submodules(rootdir):
    """Return a list of submodule paths configured in .gitmodules."""
    gitmodules = os.path.join(rootdir, ".gitmodules")
    if not os.path.isfile(gitmodules):
        return []
    result = subprocess.run(
        [
            "git",
            "config",
            "--file",
            gitmodules,
            "--get-regexp",
            r"^submodule\..*\.path$",
        ],
        cwd=rootdir,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if result.returncode != 0 or not result.stdout.strip():
        return []
    return [line.split(None, 1)[1] for line in result.stdout.strip().splitlines()]


def checkout_submodules(rootdir, branch_name):
    """Initialize all submodules and check out branch_name in each."""
    submodules = get_submodules(rootdir)
    if not submodules:
        return
    print(f"Checking out {len(submodules)} submodule(s) on branch: {branch_name}")
    subprocess.check_call(["git", "submodule", "update", "--init"], cwd=rootdir)
    for rel_path in submodules:
        sub_path = os.path.join(rootdir, rel_path)
        exists = (
            subprocess.run(
                ["git", "show-ref", "--verify", "--quiet", f"refs/heads/{branch_name}"],
                cwd=sub_path,
            ).returncode
            == 0
        )
        if exists:
            subprocess.check_call(["git", "checkout", branch_name], cwd=sub_path)
        else:
            subprocess.check_call(["git", "checkout", "-b", branch_name], cwd=sub_path)
        print(f"  Submodule '{rel_path}' -> branch '{branch_name}'")


def get_value_from_file(filepath, search_string):
    ret = ""
    curdir = os.getcwd()
    os.chdir(rootdir)
    with open(filepath, "r") as file:
        lines = file.readlines()
    for line in lines:
        if line.startswith("#"):
            continue
        if search_string in line:
            if "=" in line:
                _, value = line.split("=", 1)
                ret = value.strip()
                break
            elif ":" in line:
                key, value = line.split(":", 1)
                ret = value.strip()
                break
    return ret
    os.chdir(curdir)


def run_command(command):
    result = subprocess.run(
        command, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
    )
    if result.returncode != 0:
        print(f"Command '{command}' failed with error:\n{result.stderr}")
        sys.exit(1)
    return result.stdout.strip()


def replace_string_in_file(filepath, search_string, replacement_string):
    curdir = os.getcwd()
    os.chdir(rootdir)
    with open(filepath, "r") as file:
        lines = file.readlines()
    with open(filepath, "w") as file:
        for line in lines:
            if search_string in line:
                file.write(replacement_string)
            else:
                file.write(line)
    os.chdir(curdir)


def set_value_in_file(filepath, search_string, value):
    curdir = os.getcwd()
    os.chdir(rootdir)
    with open(filepath, "r") as file:
        lines = file.readlines()
    with open(filepath, "w") as file:
        for line in lines:
            if search_string in line:
                if "=" in line:
                    key, _ = line.split("=", 1)
                    file.write(f"{key}={value}\n")
                elif ":" in line:
                    key, _ = line.split(":", 1)
                    file.write(f"{key}: {value}\n")
            else:
                file.write(line)
    os.chdir(curdir)


def main():
    global rootdir
    rootdir = run_command("git rev-parse --show-toplevel")

    # Prompt for project type
    projectid = input("Select project type (1. Flutter, 2. React, 3. Python): ")
    project_types = {"1": "flutter", "2": "react", "3": "python"}
    if projectid not in project_types:
        print("Invalid project type")
        sys.exit(1)
    project = get_handler(project_types[projectid])
    print(f"Selected project type: {project.name} (repository root)")

    # Prompt for version type
    versionid = input("Enter version type (1. major, 2. minor, 3. bugfix): ")
    if versionid == "1":
        version_type = "major"
    elif versionid == "2":
        version_type = "minor"
    elif versionid == "3":
        version_type = "bugfix"
    else:
        print("Invalid version type")
        sys.exit(1)

    print(f"Get the current version from project config")
    branch_from_version = False
    if len(sys.argv) > 1:
        oldversion = sys.argv[1]
        branch_from_version = True
    else:
        try:
            oldversion = project.get_version(rootdir)
        except Exception:
            print(f"Failed to retrieve version from {project.version_file}")
            oldversion = None
    if oldversion == None:
        print("Could not auto detect version information")
        oldversion = input("Enter the old version to base on: ")
    if not is_semver(oldversion):
        print(
            "Invalid version format. Expected MAJOR.MINOR.PATCH (for example, 1.2.3)."
        )
        sys.exit(1)

    # Increment the version number based on user selection
    if branch_from_version and oldversion:
        # Use the provided version as base
        if version_type == "major":
            major, minor, bugfix = oldversion.split(".")
            major = str(int(major) + 1)
            minor = "0"
            bugfix = "0"
        elif version_type == "minor":
            major, minor, bugfix = oldversion.split(".")
            minor = str(int(minor) + 1)
            bugfix = "0"
        elif version_type == "bugfix":
            major, minor, bugfix = oldversion.split(".")
            bugfix = str(int(bugfix) + 1)
    else:
        # Branch from main - use latest version found or start fresh
        if oldversion:
            if version_type == "major":
                major, minor, bugfix = oldversion.split(".")
                major = str(int(major) + 1)
                minor = "0"
                bugfix = "0"
            elif version_type == "minor":
                major, minor, bugfix = oldversion.split(".")
                minor = str(int(minor) + 1)
                bugfix = "0"
            elif version_type == "bugfix":
                major, minor, bugfix = oldversion.split(".")
                bugfix = str(int(bugfix) + 1)
        else:
            # No version found, start with 1.0.0
            major, minor, bugfix = "1", "0", "0"
        oldversion = "main"

    newversion = f"{major}.{minor}.{bugfix}"
    app_name = os.path.basename(rootdir)
    branch_name = f"{app_name}_{newversion}"

    # Checkout a new branch based on the latest branch
    try:
        create_or_switch_branch(branch_name, oldversion)
        checkout_submodules(rootdir, branch_name)
        project.set_version(rootdir, newversion)
    except subprocess.CalledProcessError:
        print("ERROR: Failed to create new branch")
        sys.exit(1)

    # Set the remote for the new branch and push
    try:
        subprocess.check_output(["git", "push", "-u", "origin", branch_name])
        print("Remote set for new branch")
    except subprocess.CalledProcessError:
        print("Failed to set remote for new branch")

    # Set the remote for submodule branches and push
    for rel_path in get_submodules(rootdir):
        sub_path = os.path.join(rootdir, rel_path)
        try:
            sub_branch = subprocess.check_output(
                ["git", "branch", "--show-current"], cwd=sub_path, text=True
            ).strip()
            if not sub_branch:
                print(f"Skipping submodule '{rel_path}': detached HEAD")
                continue
            subprocess.check_output(
                ["git", "push", "-u", "origin", sub_branch], cwd=sub_path
            )
            print(f"Remote set for submodule '{rel_path}' branch '{sub_branch}'")
        except subprocess.CalledProcessError:
            print(f"Failed to set remote for submodule '{rel_path}'")

<<<<<<< HEAD
    timetracker_path = os.path.join(rootdir, ".timetracker")
    if os.path.isfile(timetracker_path):
        os.remove(timetracker_path)
        print("Deleted root .timetracker file")

=======
>>>>>>> kcd-inventory_2.2.0
    print("all operations completed")
    input("Log the Start Date in Milestone, recompute timetracker and press Enter...")


if __name__ == "__main__":
    main()
