import subprocess
import sys
import os
import json
import argparse
import re
import requests
from project_types import HANDLERS, detect_project_type

reltype = ""
rootdir = ""
target = "none"  # Default: do not build web or apk
verbose = False  # Default: detailed logging disabled
warnings = []  # Collect warnings to display at the end
SEMVER_PATTERN = re.compile(r"(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)")


def detect_project_type_or_prompt(rootdir):
    try:
        return detect_project_type(rootdir)
    except ValueError as error:
        print(error)

    print("Select project type:")
    for index, handler in enumerate(HANDLERS, start=1):
        print(f"{index}. {handler.name}")

    while True:
        selection = input("Enter project type number: ").strip()
        try:
            index = int(selection)
        except ValueError:
            index = 0

        if 1 <= index <= len(HANDLERS):
            return HANDLERS[index - 1]
        print(f"Invalid selection. Enter a number from 1 to {len(HANDLERS)}.")


def get_version_or_prompt(project, rootdir, branch_name):
    try:
        version = project.get_version(rootdir)
    except FileNotFoundError:
        version = None

    if version:
        return version

    branch_match = re.fullmatch(
        r"[^/]+_(?P<version>(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*))",
        branch_name,
    )
    if branch_match:
        version = branch_match.group("version")
        print(f"Detected version {version} from branch name '{branch_name}'")
        return version

    print(
        f"Could not read a version from {project.version_file} "
        f"or detect one from branch '{branch_name}'."
    )
    while True:
        version = input("Enter version (MAJOR.MINOR.PATCH): ").strip()
        if SEMVER_PATTERN.fullmatch(version):
            return version
        print("Invalid version. Enter a semantic version like 1.2.3.")


def upload_to_gdrive(
    file_path,
    remote_name=None,
    folder_id=None,
    cred_file=None,
):
    """Upload a file directly to Google Drive using a service account.

    Args:
        file_path: Local path of the file to upload
        remote_name: Destination filename on Google Drive (defaults to local basename)
        folder_id: Optional Google Drive folder ID to upload into
        cred_file: Path to the Google service account credentials JSON file

    Returns:
        bool: True if upload succeeded, False otherwise
    """
    if not os.path.isfile(file_path):
        print(f"ERROR: File not found: {file_path}")
        return False
    if not cred_file or not os.path.isfile(cred_file):
        print(f"ERROR: Credentials file not found: {cred_file}")
        return False

    try:
        from google.oauth2 import service_account
        from google.auth.transport.requests import Request

        scopes = ["https://www.googleapis.com/auth/drive.file"]
        creds = service_account.Credentials.from_service_account_file(
            cred_file, scopes=scopes
        )
        creds.refresh(Request())

        metadata = {"name": remote_name or os.path.basename(file_path)}
        if folder_id:
            metadata["parents"] = [folder_id]

        headers = {"Authorization": f"Bearer {creds.token}"}
        with open(file_path, "rb") as f:
            files = {
                "metadata": (
                    "metadata",
                    json.dumps(metadata),
                    "application/json; charset=UTF-8",
                ),
                "file": (metadata["name"], f, "application/octet-stream"),
            }
            response = requests.post(
                "https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart",
                headers=headers,
                files=files,
            )

        if response.status_code in (200, 201):
            file_id = response.json().get("id")
            print(f"Uploaded '{metadata['name']}' to Google Drive (id: {file_id})")
            return True
        else:
            print(f"Error uploading to Google Drive: {response.status_code}")
            print(response.text)
            return False
    except Exception as e:
        print(f"Error uploading to Google Drive: {e}")
        return False


def run_command(command, retries=0, retry_delay=5):
    """Run a shell command with optional retry mechanism.

    Args:
        command: The command to execute
        retries: Number of times to retry on failure (default: 0)
        retry_delay: Seconds to wait between retries (default: 5)

    Returns:
        Command output as string
    """
    import time

    attempt = 0
    max_attempts = retries + 1

    while attempt < max_attempts:
        if verbose:
            if attempt > 0:
                print(f"Retry attempt {attempt}/{retries} for command: {command}")
            else:
                print(f"Running command: {command}")

        result = subprocess.run(
            command,
            shell=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        if result.returncode == 0:
            if verbose and result.stdout:
                print(f"Command output:\n{result.stdout}")
            return result.stdout.strip()

        # Command failed
        attempt += 1
        if attempt < max_attempts:
            print(f"Command '{command}' failed (attempt {attempt}/{max_attempts})")
            print(f"Error: {result.stderr}")
            print(f"Retrying in {retry_delay} seconds...")
            time.sleep(retry_delay)
        else:
            # Final attempt failed
            print(
                f"Command '{command}' failed after {max_attempts} attempts with error:\n{result.stderr}"
            )
            sys.exit(1)

    return result.stdout.strip()


def update_changelog(app, version):
    print("generate the changelog from git log")
    base_branch = run_command("git merge-base origin/main HEAD")
    logs = run_command(f"git log {base_branch}..HEAD --pretty=%B")
    log_messages = logs.split("\n\n")
    filtered_log_messages = []
    for log_message in log_messages:
        first_line = log_message.split("\n")[0]
        if (
            first_line.startswith("feature:")
            or first_line.startswith("feat:")
            or first_line.startswith("fix:")
        ):
            filtered_log_messages.append(log_message)
    log_messages = filtered_log_messages
    log_messages.reverse()

    app_label = os.path.basename(rootdir) if app == "." else app
    changelog_file = os.path.join(rootdir, app, f"changelog_{app_label}.json")
    if os.path.isfile(changelog_file):
        with open(changelog_file, "r") as file:
            changelog = json.load(file)
    else:
        print(f"Changelog file not found, creating: {changelog_file}")
        changelog = {}

    print(f"write changelog: {changelog_file}")
    if f"{version}" in changelog.keys():
        for msg in log_messages:
            if msg.startswith("feature:") or msg.startswith("feat:"):
                # Determine the prefix to remove
                prefix = "feature:" if msg.startswith("feature:") else "feat:"
                clean_msg = msg.replace(prefix, "").strip()
                if clean_msg not in changelog[f"{version}"]["features"]:
                    changelog[f"{version}"]["features"].append(clean_msg)
            elif msg.startswith("fix:"):
                clean_msg = msg.replace("fix:", "").strip()
                if clean_msg not in changelog[f"{version}"]["fixes"]:
                    changelog[f"{version}"]["fixes"].append(clean_msg)
    else:
        changelog[f"{version}"] = {"features": [], "fixes": []}
        for msg in log_messages:
            if msg.startswith("feature:") or msg.startswith("feat:"):
                # Determine the prefix to remove
                prefix = "feature:" if msg.startswith("feature:") else "feat:"
                clean_msg = msg.replace(prefix, "").strip()
                changelog[f"{version}"]["features"].append(clean_msg)
            elif msg.startswith("fix:"):
                clean_msg = msg.replace("fix:", "").strip()
                changelog[f"{version}"]["fixes"].append(clean_msg)

    # Sort the changelog dictionary by keys in descending order using semantic versioning
    def version_key(version_string):
        """Convert version string to tuple of integers for proper sorting."""
        try:
            return tuple(map(int, version_string.split(".")))
        except ValueError:
            # If parsing fails, return a tuple that sorts to the end
            return (0, 0, 0)

    changelog = dict(
        sorted(changelog.items(), key=lambda x: version_key(x[0]), reverse=True)
    )
    with open(changelog_file, "w") as file:
        json.dump(changelog, file, indent=4)

    testspec_path = os.path.join(rootdir, "test", "nitya_seva.md")
    if not os.path.isfile(testspec_path):
        return

    print("Testcases refreshing")
    with open(testspec_path, "r+") as testspec:
        content = testspec.read()
        testspec.seek(0)
        testspec.write(content.replace("-[x]", "-[]"))
        testspec.truncate()
        # Load the updated changelog
        with open(changelog_file, "r") as f:
            changelog = json.load(f)

        # Get the first (latest) version's features
        first_version = next(iter(changelog))
        features = changelog[first_version].get("features", [])

        # Read the test spec again to update after "# new features"
        testspec.seek(0)
        content = testspec.read()
        split_marker = "# new features"
        if split_marker in content:
            before, _ = content.split(split_marker, 1)
            new_content = before + split_marker + "\n"
            for feature in features:
                new_content += f"-[] {feature}\n"
            testspec.seek(0)
            testspec.write(new_content)
            testspec.truncate()


def set_parameters():
    global rootdir
    global reltype
    global target
    global verbose

    # Parse command line arguments
    parser = argparse.ArgumentParser(
        description="Build and release Flutter, React, or Python project",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python 02_release.py --type release
  python 02_release.py --type release --target web
  python 02_release.py --type release --target apk
  python 02_release.py --type test --target both
  python 02_release.py --type test --target none
  python 02_release.py -t release -T web
  python 02_release.py --type release
  python 02_release.py --type release --verbose
        """,
    )
    parser.add_argument(
        "-t",
        "--type",
        choices=["release", "test"],
        required=True,
        help="Release type: release or test",
    )
    parser.add_argument(
        "-T",
        "--target",
        choices=["web", "apk", "both", "none"],
        default="none",
        help="Build target: web, apk, both, or none (default: none)",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Enable detailed logging of commands being run",
    )

    args = parser.parse_args()

    reltype = args.type
    target = args.target
    verbose = args.verbose

    print(f"Release type: {reltype}")
    print(f"Target: {target}")
    print(f"Verbose logging: {verbose}")

    rootdir = run_command("git rev-parse --show-toplevel")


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
    os.chdir(curdir)
    return ret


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


def apply_dart_fix(cwd):
    """Run dart fix --apply in the given directory."""
    try:
        result = subprocess.run(
            "dart fix --apply",
            capture_output=True,
            text=True,
            shell=True,
            cwd=cwd,
        )
        print(result.stdout)
        if result.returncode != 0:
            print(result.stderr)
    except subprocess.CalledProcessError as e:
        print(f"CalledProcessError: {e}")
    except FileNotFoundError as e:
        print(f"FileNotFoundError: {e}")
    except Exception as e:
        print(f"An unexpected error occurred: {e}")


def merge_branch_into_main(cwd, branch_name):
    """Merge branch_name into main in the given repo directory, pausing on conflicts."""
    print(f"Merging '{branch_name}' into main in {cwd}")
    subprocess.check_call(["git", "checkout", "main"], cwd=cwd)
    subprocess.check_call(["git", "pull"], cwd=cwd)
    merge_result = subprocess.run(
        ["git", "merge", branch_name],
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if merge_result.returncode != 0:
        print(merge_result.stdout)
        print(merge_result.stderr)
        while True:
            unmerged = subprocess.run(
                ["git", "ls-files", "-u"],
                cwd=cwd,
                stdout=subprocess.PIPE,
                text=True,
            ).stdout.strip()
            if not unmerged:
                break
            input(
                f"Merge conflicts detected in {cwd}. Resolve conflicts, stage the files "
                "(git add), and press Enter to resume..."
            )
        merge_head_path = subprocess.check_output(
            ["git", "rev-parse", "--git-path", "MERGE_HEAD"],
            cwd=cwd,
            text=True,
        ).strip()
        if not os.path.isabs(merge_head_path):
            merge_head_path = os.path.join(cwd, merge_head_path)
        if os.path.exists(merge_head_path):
            subprocess.check_call(["git", "commit", "--no-edit"], cwd=cwd)
    subprocess.check_call(["git", "push", "origin", "main"], cwd=cwd)
    print(f"Successfully merged '{branch_name}' into main and pushed ({cwd})")


def commit_and_push(cwd, commit_message):
    """Commit all changes and push to origin in the given repo directory."""
    status = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if status.returncode != 0:
        print(f"Failed to check git status in {cwd}:\n{status.stderr}")
        return
    if status.stdout.strip():
        subprocess.check_call(["git", "add", "-A"], cwd=cwd)
        subprocess.check_call(["git", "commit", "-m", commit_message], cwd=cwd)
        subprocess.check_call(["git", "push", "origin"], cwd=cwd)
    else:
        print(f"No changes to commit in {cwd}")


def create_sample_config(rootdir):
    """Copy the config folder and blank values only in structured config files."""
    import configparser
    import re
    import shutil
    import yaml

    try:
        import tomllib
    except ModuleNotFoundError:
        import tomli as tomllib

    config_dir = os.path.join(rootdir, "config")
    sample_dir = os.path.join(rootdir, "config_sample")
    if not os.path.isdir(config_dir):
        print(f"Config folder not found, skipping sample creation: {config_dir}")
        return

    if os.path.isdir(sample_dir):
        shutil.rmtree(sample_dir)

    shutil.copytree(config_dir, sample_dir, symlinks=True)

    def blank_json_leaves(value):
        if isinstance(value, dict):
            return {key: blank_json_leaves(child) for key, child in value.items()}
        if isinstance(value, list):
            return [blank_json_leaves(child) for child in value]
        return ""

    for dirpath, _, filenames in os.walk(sample_dir):
        for filename in filenames:
            filepath = os.path.join(dirpath, filename)
            if os.path.islink(filepath):
                continue

            suffix = os.path.splitext(filename)[1].lower()
            if suffix in (".pem", ".key", ".p12", ".pfx"):
                with open(filepath, "w", encoding="utf-8") as file:
                    file.write("")
                continue

            try:
                with open(filepath, "r", encoding="utf-8") as file:
                    content = file.read()
            except (UnicodeDecodeError, OSError):
                continue

            if suffix == ".json":
                try:
                    parsed = json.loads(content)
                except json.JSONDecodeError:
                    continue
                if not isinstance(parsed, dict):
                    continue
                content = json.dumps(
                    blank_json_leaves(parsed), indent=2, ensure_ascii=False
                ) + "\n"
            elif suffix in (".yaml", ".yml"):
                try:
                    parsed = yaml.safe_load(content)
                except yaml.YAMLError:
                    continue
                if not isinstance(parsed, dict):
                    continue
            elif suffix == ".toml":
                try:
                    tomllib.loads(content)
                except tomllib.TOMLDecodeError:
                    continue
            elif suffix == ".ini":
                parser = configparser.ConfigParser(interpolation=None)
                try:
                    parser.read_string(content)
                except configparser.Error:
                    continue
                if not any(parser.items(section) for section in parser.sections()):
                    continue
            else:
                continue

            if suffix in (".yaml", ".yml", ".toml", ".ini"):
                blanked_lines = []
                for line in content.splitlines(keepends=True):
                    line_ending = "\n" if line.endswith("\n") else ""
                    line_body = line[:-1] if line_ending else line
                    stripped = line_body.lstrip()
                    if not stripped or stripped.startswith(("#", "//", ";")):
                        blanked_lines.append(line_body + line_ending)
                        continue

                    match = re.match(
                        r'^(\s*(?:[-]\s*)?(?:export\s+)?["\']?[^"\'=:#]+["\']?\s*[:=]\s*)(.*)$',
                        line_body,
                    )
                    if match:
                        line_body = match.group(1) + ('""' if suffix == ".toml" else "")
                    blanked_lines.append(line_body + line_ending)
                content = "".join(blanked_lines)

            with open(filepath, "w", encoding="utf-8") as file:
                file.write(content)

    print(f"Created sample config folder with blank values: {sample_dir}")


def main():
    set_parameters()

    os.chdir(rootdir)

    # Detect the project type from its project files.
    project = detect_project_type_or_prompt(rootdir)
    app = "."
    print(f"Detected project type: {project.name}")

    # get the branch name
    branch_name = run_command("git rev-parse --abbrev-ref HEAD")
    branch_name = branch_name.lstrip()
    version = get_version_or_prompt(project, rootdir, branch_name)

    if branch_name != "main":
        # update changelog
        update_changelog(app, version)

        # detect submodules
        submodules = get_submodules(rootdir)
        commit_message = f"release {branch_name}"

        # Applying dart fix
        if project.name == "flutter":
            apply_dart_fix(rootdir)
            for rel_path in submodules:
                sub_path = os.path.join(rootdir, rel_path)
                if os.path.isfile(os.path.join(sub_path, "pubspec.yaml")):
                    print(f"Applying dart fix in submodule '{rel_path}'")
                    apply_dart_fix(sub_path)

        # create sample config
        create_sample_config(rootdir)

        # Commit and push changes in submodule
        for rel_path in submodules:
            sub_path = os.path.join(rootdir, rel_path)
            if not os.path.isdir(sub_path):
                continue
            commit_and_push(sub_path, commit_message)

        # commit all changes and push to git
        commit_and_push(rootdir, commit_message)

    # Build based on project type and target parameter
    if project.name == "flutter":
        run_command("flutter clean")
        run_command("flutter pub get")
    elif project.name == "react":
        run_command("npm install")

    if target in ["web", "both"]:
        print("building for web")
        if project.name == "flutter":
            run_command("flutter clean")
            run_command("flutter build web")
        elif project.name == "react":
            run_command("npm run build")
        else:
            print(f"Skipping web build for {project.name} project")

    if reltype == "release":
        # merge feature branch into main (submodules first, then main repo)
        if branch_name != "main":
            for rel_path in get_submodules(rootdir):
                sub_path = os.path.join(rootdir, rel_path)
                if not os.path.isdir(sub_path):
                    continue
                sub_branch = subprocess.check_output(
                    ["git", "branch", "--show-current"],
                    cwd=sub_path,
                    text=True,
                ).strip()
                if not sub_branch or sub_branch == "main":
                    continue
                merge_branch_into_main(sub_path, sub_branch)
            merge_branch_into_main(rootdir, branch_name)

        # apk deployment
        if target in ["apk", "both"]:
            if project.name == "flutter":
                run_command("flutter build apk --release")
                app_name = project.get_app_name(rootdir, app) or os.path.basename(
                    rootdir
                )
                cred_file = os.path.join(
                    rootdir, "config", f"{app_name}-gdrive-credentials.json"
                )
                apk_path = "build/app/outputs/flutter-apk/app-release.apk"
                if os.path.exists(apk_path):
                    upload_to_gdrive(
                        apk_path,
                        remote_name=f"{app_name}_v{version}.apk",
                        cred_file=cred_file,
                    )
                else:
                    print("ERROR: APK not found")
            else:
                print(f"Skipping APK build for {project.name} project")

    input("Log the time taken in github milestone and press Enter...")

    # Print all warnings at the end
    if warnings:
        print("\n" + "=" * 70)
        print("⚠️  WARNINGS SUMMARY")
        print("=" * 70)
        for i, warning in enumerate(warnings, 1):
            print(f"{i}. {warning}")
        print("=" * 70)
    else:
        print("\n✅ All operations completed successfully with no warnings!")

    print("all operations completed")


if __name__ == "__main__":
    main()
