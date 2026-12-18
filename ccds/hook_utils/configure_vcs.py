# type: ignore
# ruff: noqa
import os
import re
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


def _set_existing_github_origin(directory: Union[str, Path], remote_url: str) -> None:
    """Set or add origin in the selected local checkout, never pushing changes."""
    directory = Path(directory)
    if not directory.is_dir():
        raise ValueError(f"Directory '{directory}' does not exist")
    if not (directory / ".git").exists():
        subprocess.run(["git", "init"], cwd=directory, check=True, capture_output=True)
    remotes = subprocess.run(
        ["git", "remote"],
        cwd=directory,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.splitlines()
    operation = "set-url" if "origin" in remotes else "add"
    subprocess.run(["git", "remote", operation, "origin", remote_url], cwd=directory, check=True)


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
        # GitHub operations: validate identifiers before legacy GH subprocess calls.
        if not re.fullmatch(r"[A-Za-z0-9._-]{1,100}", repo_name):
            raise ValueError("Invalid GitHub repository name")
        github_username = _gh("api user -q .login", capture_output=True, text=True).stdout.strip()
        if not re.fullmatch(r"[A-Za-z0-9-]{1,39}", github_username):
            raise ValueError("Invalid GitHub account name")

        # Create or link a repository without an interactive prompt.
        if _github_repo_exists(github_username, repo_name):
            remote_url = _get_gh_remote_url(github_username, repo_name)
            _set_existing_github_origin(directory, remote_url)
            print("Existing GitHub repository linked as origin (no automatic push).")
            return True

        if not init_local_git_repo(directory):
            return False
        command = [
            "gh",
            "repo",
            "create",
            repo_name,
            f"--{visibility}",
            "--source=.",
            "--remote=origin",
            "--push",
        ]
        if description:
            command.extend(["--description", description])
        subprocess.run(command, cwd=directory, check=True)

        print("Repository configuration complete on GitHub!")

        return True

    except Exception as e:
        print(f"Error during repository configuration: {e}")
        return False


def _gh(command: str, **kwargs) -> subprocess.CompletedProcess:
    """Run a GitHub CLI command and return the result."""
    return subprocess.run(f"gh {command}", shell=True, check=True, **kwargs)


def _get_gh_remote_url(github_username: str, repo_name: str) -> str:
    """Return a complete GitHub remote URL for the configured protocol."""
    try:
        protocol = _gh("config get git_protocol", capture_output=True, text=True).stdout.strip()
    except subprocess.CalledProcessError:
        protocol = "https"
    if protocol == "ssh":
        return f"git@github.com:{github_username}/{repo_name}.git"
    if protocol == "https":
        return f"https://github.com/{github_username}/{repo_name}.git"
    raise ValueError(f"Unexpected GitHub protocol: {protocol}")


def _github_repo_exists(username: str, repo_name: str) -> bool:
    """Check if a GitHub repository exists."""
    try:
        _gh(f"repo view {username}/{repo_name}", capture_output=True)
        return True
    except subprocess.CalledProcessError:
        return False


# TODO: Add SSH deploy key management in a separate reviewed PR.
