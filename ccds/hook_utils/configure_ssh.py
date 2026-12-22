# type: ignore
# ruff: noqa
import os
import subprocess
from pathlib import Path
from typing import Literal, Union, Optional


def _ssh_keygen(*args: str, **kwargs) -> subprocess.CompletedProcess:
    """Lance ssh-keygen sans shell : le commentaire saisi ne peut pas injecter de commande."""
    return subprocess.run(["ssh-keygen", *args], check=True, **kwargs)


def generate_personal_ssh_keys(directory: str | Path, key_name: str, comment: Optional[str]) -> bool:
    """Generate personal and private ssh keys in specified directory.

    These keys are meant to access project-specific remote resources
    such as databases or webservers without having to save them into
    ~/.ssh
    """
    try:
        directory = Path(directory)
        if not directory.is_dir():
            raise ValueError(f"Directory '{directory}' does not exist.")

        private_key_path = directory / key_name
        public_key_path = directory / f"{key_name}.pub"

        # Generate SSH key pair
        _ssh_keygen("-t", "ed25519", "-f", str(private_key_path), "-C", comment or "", "-N", "")

        # Confirm files exist
        if not private_key_path.exists() or not public_key_path.exists():
            raise RuntimeError("Failed to generate SSH key files.")

        return True
    except Exception as e:
        print(f"Error generating ssh keys: {e}")
        return False
    # Returns True if both key files are generated successfully.


def generate_ssh_config_file(directory: str | Path) -> bool:
    """Generate the config.ssh file."""
    try:
        directory = Path(directory)
        config_path = directory / "config.ssh"
        if not directory.is_dir():
            raise ValueError(f"Directory '{directory}' does not exist.")
        # Write minimal SSH config example
        config_content = "Host *\n    IdentitiesOnly yes\n    ForwardAgent no\n"
        config_path.write_text(config_content)
        # Confirm file exists
        if not config_path.exists():
            raise RuntimeError("Failed to create config.ssh file.")
        return True
    except Exception as e:
        print(f"Error generating config.ssh file: {e}")
        return False
    # Returns True if config.ssh is created successfully.
