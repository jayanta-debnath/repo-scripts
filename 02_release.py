import subprocess
import sys
import os
import shutil
import json
import argparse
from datetime import datetime, time
import firebase_admin
from firebase_admin import credentials
import requests
from project_types import detect_project_type

reltype = ""
hostingsite = ""
rootdir = ""
target = "both"  # Default: build both web and apk
verbose = False  # Default: detailed logging disabled
warnings = []  # Collect warnings to display at the end


def upload_to_gdrive(
    file_path,
    remote_name=None,
    folder_id=None,
    cred_file="../garuda-1ba07-firebase-adminsdk-fbsvc-c07e3d6e0a.json",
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
        if first_line.startswith("feature:") or first_line.startswith("feat:") or first_line.startswith("fix:"):
            filtered_log_messages.append(log_message)
    log_messages = filtered_log_messages
    log_messages.reverse()

    changelog_file = f"{rootdir}/{app}/changelog_{app}.json"
    print(f"write changelog: {changelog_file}")
    with open(changelog_file, "r") as file:
        changelog = json.load(file)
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

    print("Testcases refreshing")
    with open(f"{rootdir}/test/nitya_seva.md", "r+") as testspec:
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
    global app_selection
    global verbose

    # Parse command line arguments
    parser = argparse.ArgumentParser(
        description="Build and release Flutter or React application",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python 02_release.py --type release
  python 02_release.py --type release --target web
  python 02_release.py --type release --target apk
  python 02_release.py --type test --target both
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
        choices=["web", "apk", "both"],
        default="both",
        help="Build target: web, apk, or both (default: both)",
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
        ["git", "config", "--file", gitmodules, "--get-regexp", r"^submodule\..*\.path$"],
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


def release():
    os.chdir(rootdir)

    # get project type - flutter or react
    project = detect_project_type(rootdir)
    app = "."
    print(f"Detected project type: {project.name}")

    # get the branch name
    branch_name = run_command("git rev-parse --abbrev-ref HEAD")
    branch_name = branch_name.lstrip()
    version_file = os.path.join(app, project.version_file)
    version = project.get_version(rootdir, [app])
    if not version:
        print(f"ERROR: Could not read version from {version_file}")
        sys.exit(1)

    # fetch version suffix
    version_suffix = "0"
    if project.name == "flutter":
        version_full = get_value_from_file(version_file, "version")
        if "+" in version_full:
            version_suffix = version_full.split("+")[1].strip()

    input("Log the time taken in github milestone and press Enter...")

    if branch_name != "main":
        # update changelog
        update_changelog(app, version)

        # detect submodules
        submodules = get_submodules(rootdir)
        commit_message = (
            "post release changes" if branch_name == "main" else f"release {branch_name}"
        )

        if project.name == "flutter":
            # Applying dart fix
            apply_dart_fix(rootdir)
            for rel_path in submodules:
                sub_path = os.path.join(rootdir, rel_path)
                if os.path.isfile(os.path.join(sub_path, "pubspec.yaml")):
                    print(f"Applying dart fix in submodule '{rel_path}'")
                    apply_dart_fix(sub_path)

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

    if reltype == "release":
        # apk deployment                   
        if target in ["apk", "both"]:
            if project.name == "flutter":
                # android build
                run_command("flutter build apk --release")

                # Upload APK to Google Drive
                apk_path = "build/app/outputs/flutter-apk/app-release.apk"
                app_name = project.get_app_name(rootdir, app) or os.path.basename(rootdir)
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

        ###############################
        # Update Remote Config values #
        ###############################
        print("update firebase remote config")

        # Get app prefix by removing 'vkh' from app name
        app_prefix = app[3:]  # Remove first 3 characters

        print(f"Setting {app_prefix}_version = {version}")
        update_remote_config(f"{app_prefix}_version", version, cred_file=cred_file)

        print(f"Setting {app_prefix}_version_suffix = {version_suffix}")
        update_remote_config(
            f"{app_prefix}_version_suffix", version_suffix, cred_file=cred_file
        )

        update = input(
            "Do you want to force the users to update to the new version? (y/n)"
        )
        trigger = "false"
        if update == "y":
            trigger = "true"
        print(f"Setting {app_prefix}_trigger_update = {trigger}")
        update_remote_config(
            f"{app_prefix}_trigger_update", "true", cred_file=cred_file
        )

        if branch_name != "main":
            input("Raise a PR to main branch. Press Enter after PR is merged...")
            print("Checking out main branch after release")
            run_command("git checkout main")
            run_command("git pull")


def main():
    set_parameters()

    if reltype == "release" and is_temple_service_time():
        warning = (
            "Warning: Release started during temple service time "
            "(Saturday/Sunday with 30-minute buffer)."
        )
        warnings.append(warning)
        print("\n" + "!" * 70)
        print(warning)
        print(
            "Proceeding may impact service time. Press Enter to continue or Ctrl+C to cancel."
        )
        print("!" * 70 + "\n")
        input()

    release()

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
