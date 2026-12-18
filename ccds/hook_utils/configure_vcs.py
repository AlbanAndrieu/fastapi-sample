# type: ignore
# ruff: noqa
import os
import subprocess
from pathlib import Path
from typing import Literal, Union

# ---------------------------------------------------------------------------- #
#                                      Git                                     #
# ---------------------------------------------------------------------------- #


def init_local_git_repo(directory: str | Path, _make_initial_commit: bool = True) -> bool:
    """
    Initialize a local git repository without any GitHub integration.

    Args:
        directory: Directory where the repository will be created
        _make_initial_commit: Whether to make initial commit (for testing)

    Returns:
        bool: True if initialization was successful, False otherwise
    """
    try:
        if not _check_git_cli_installed():
            raise RuntimeError("git CLI is required but not installed")

        directory = Path(directory)
        if not directory.is_dir():
            raise ValueError(f"Directory '{directory}' does not exist.")

        os.chdir(directory)

        if not (directory / ".git").is_dir():
            _git("init")
            if _make_initial_commit:
                _git("add .")
                _git("commit -m 'Initial commit'")

        return True
    except Exception as e:
        print(f"Error during repository initialization: {e}")
        return False


def _git(command: str, **kwargs) -> subprocess.CompletedProcess:
    """Run a git command and return the result."""
    return subprocess.run(f"git {command}", shell=True, check=True, **kwargs)


def _check_git_cli_installed() -> bool:
    """Check whether git cli is installed"""
    try:
        subprocess.run("git --version", shell=True, check=True, capture_output=True)
        return True
    except subprocess.CalledProcessError:
        return False


# ---------------------------------------------------------------------------- #
#                                 Git + Github                                 #
# ---------------------------------------------------------------------------- #


def configure_github_repo(
    directory: Union[str, Path],
    repo_name: str,
    visibility: Literal["private", "public"] = "private",
    description: str = "",
) -> bool:
    """
    Configure a Git repository locally and optionally on GitHub with specified branch protections.

    Args:
        directory: Directory where the repository will be created or updated
        repo_name: Name of the repository
        visibility: Whether to upload to github as a public or private repo

    Returns:
        bool: True if configuration was successful, False otherwise
    """
    try:
        subprocess.run("gh --version", shell=True, check=True, capture_output=True)
    except subprocess.CalledProcessError:
        raise RuntimeError("GitHub CLI is not installed. Please install and try again.")
    try:
        subprocess.run("gh auth status", shell=True, check=True, capture_output=True)
    except subprocess.CalledProcessError:
        raise RuntimeError("GitHub CLI not authenticated. Please run `gh auth login` and try again.")

    try:
        # GitHub operations
        github_username = _gh("api user -q .login", capture_output=True, text=True).stdout.strip()

        # Create or update GitHub repository
        if not _github_repo_exists(github_username, repo_name):
            # Initialize local repository
            if not init_local_git_repo(directory):
                return False
            _gh(
                f"repo create {repo_name} --{visibility} --source=. --remote=origin --push " + (f"--description '{description}'" if description else ""),
            )
        else:
            remote_url = _get_gh_remote_url(github_username, repo_name)
            raise RuntimeError(f"GitHub repo already exists at {remote_url}")
            # Proposed fix: If a repo already exists, automatically set the existing remote as origin if not set, relevant for non-interactive environments.
            remote_url = _get_gh_remote_url(github_username, repo_name)
            existing_remotes = subprocess.run("git remote", shell=True, capture_output=True, text=True)
            if "origin" not in existing_remotes.stdout:
                _git(f"remote add origin {remote_url}")
            else:
                _git(f"remote set-url origin {remote_url}")
            # remote_url = _get_gh_remote_url(github_username, repo_name)
            # try:
            #     _git(f"remote set-url origin {remote_url}")
            # except subprocess.CalledProcessError:
            #     _git(f"remote add origin {remote_url}")

        # Push to newly created origin
        _git("push -u origin main")

        print("Repository configuration complete on GitHub!")

        return True

    except Exception as e:
        print(f"Error during repository configuration: {e}")
        return False


def _gh(command: str, **kwargs) -> subprocess.CompletedProcess:
    """Run a GitHub CLI command and return the result."""
    return subprocess.run(f"gh {command}", shell=True, check=True, **kwargs)


def _get_gh_remote_url(github_username: str, repo_name: str) -> Literal["https", "ssh"]:
    """Returns whether the github protocol is https or ssh from user's config"""
    try:
        protocol = _gh("config get git_protocol", capture_output=True, text=True).stdout.strip()
        if protocol == "ssh":
            return f"git@github.com:{github_username}/{repo_name}.git"
        elif protocol == "https":
            return f"https://github.com/{github_username}/{repo_name}"
        else:
            raise ValueError(f"Unexepected GitHub protocol {protocol}")
    except subprocess.CalledProcessError:
        # Default to https if not set
        return "https"


def _github_repo_exists(username: str, repo_name: str) -> bool:
    """Check if a GitHub repository exists."""
    try:
        _gh(f"repo view {username}/{repo_name}", capture_output=True)
        return True
    except subprocess.CalledProcessError:
        return False


# ---------------------------------------------------------------------------- #
#                            GitHub SSH Deploy Keys                            #
# ---------------------------------------------------------------------------- #

def add_github_ssh_deploy_key(directory: Union[str, Path], public_key_path: str, title: str = "deploy-key", read_only: bool = True) -> bool:
    """
    Add a deploy key to the specified GitHub repo for SSH-based deployment.

    Args:
        directory: Path to the local git repo (should be linked to a GitHub repo)
        public_key_path: Path to public SSH key to add
        title: Name for the deploy key
        read_only: If True, deploy key will be read-only

    Returns:
        bool: True if successful, False otherwise
    """
    import json
    try:
        subprocess.run("gh --version", shell=True, check=True, capture_output=True)
        subprocess.run("gh auth status", shell=True, check=True, capture_output=True)
    except subprocess.CalledProcessError:
        print("GitHub CLI not installed or not authenticated")
        return False

    directory = Path(directory)
    if not (directory / ".git").is_dir():
        print(f"Directory '{directory}' is not a git repo.")
        return False

    # Determine repo name and owner from remote
    repo_url = subprocess.run("git remote get-url origin", shell=True, cwd=directory, check=True, capture_output=True, text=True).stdout.strip()
    if repo_url.startswith("git@github.com:"):
        owner_repo = repo_url.split(":", 1)[1].replace(".git", "")
    elif repo_url.startswith("https://github.com/"):
        owner_repo = repo_url.split("github.com/", 1)[1].replace(".git", "")
    else:
        print(f"Unrecognized GitHub repo URL: {repo_url}")
        return False

    with open(public_key_path, "r") as pkf:
        pubkey = pkf.read().strip()
    payload = {
        "title": title,
        "key": pubkey,
        "read_only": read_only
    }
    cmd = f"gh api repos/{owner_repo}/keys -f title='{title}' -f key='{pubkey}' -F read_only={'true' if read_only else 'false'}"
    try:
        result = subprocess.run(cmd, shell=True, check=True, capture_output=True, text=True, cwd=directory)
        print("Deploy key added:", result.stdout)
        return True
    except subprocess.CalledProcessError as e:
        print(f"Failed to add deploy key: {e.stderr}")
        return False

