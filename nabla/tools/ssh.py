import os
import subprocess
import time
from collections import Counter
from pathlib import Path

from nabla.utils.logger import logger

# os.path.exists ne développe pas « ~ » : sans expanduser, la vérification ne tournait jamais.
KEY_PATH = os.path.expanduser("~/.ssh/id_ed25519")
ROTATION_DAYS = 90


def stale_public_keys(home_root: Path, now: float | None = None) -> list[Path]:
    """Clés id_rsa.pub plus vieilles que ROTATION_DAYS ; les dossiers illisibles sont ignorés comme le faisait find."""
    cutoff = (now if now is not None else time.time()) - ROTATION_DAYS * 86400
    stale = []
    for root, _dirs, files in os.walk(home_root, onerror=lambda _err: None):
        if "id_rsa.pub" in files:
            path = Path(root) / "id_rsa.pub"
            if path.stat().st_mtime < cutoff:
                stale.append(path)
    return sorted(stale)


def duplicate_keys(authorized_keys: Path) -> dict[str, int]:
    """Clés publiques (type et corps) présentes plusieurs fois dans authorized_keys."""
    if not authorized_keys.is_file():
        return {}
    lines = authorized_keys.read_text(encoding="utf-8").splitlines()
    keys = Counter(" ".join(line.split()[:2]) for line in lines if line.strip() and not line.startswith("#"))
    return {key: count for key, count in keys.items() if count > 1}


def keys_tagged(home_root: Path, tag: str) -> list[tuple[Path, str]]:
    """Lignes d'authorized_keys dont le commentaire porte une date passée (ex. « 2023- »)."""
    hits = []
    for path in sorted(home_root.glob("*/.ssh/authorized_keys")):
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        hits += [(path, " ".join(line.split()[2:])) for line in lines if tag in line]
    return hits


def main(home_root: Path = Path("/home")) -> None:
    logger.info("Scans for public keys older than %s days to flag for rotation.", ROTATION_DAYS)
    for path in stale_public_keys(home_root):
        logger.info("Rotate key: %s", path)

    # Vérifie que la clé privée existe et reste lisible en dérivant sa clé publique.
    if os.path.exists(KEY_PATH):
        subprocess.run(["ssh-keygen", "-y", "-f", KEY_PATH], check=False)  # noqa: S603

    logger.info("Checks for duplicate or reused SSH public keys in authorized_keys.")
    for key, count in duplicate_keys(Path(KEY_PATH).parent / "authorized_keys").items():
        # Type et fin de clé seulement : de quoi la retrouver sans recopier tout le corps.
        logger.info("Duplicate key x%d: %s …%s", count, key.split()[0], key[-12:])

    logger.info("Flags keys issued in the past based on embedded key comments or tags.")
    for path, comment in keys_tagged(home_root, "2023-"):
        logger.info("Old key in %s: %s", path, comment)

    logger.info("Done")


# Aucun effet de bord à l'import : le balayage de /home ne part qu'en exécution directe.
if __name__ == "__main__":
    main()
