import datetime
import os
import subprocess
from subprocess import call

from nabla.utils.logger import logger

# os.path.exists ne développe pas « ~ » : sans expanduser, la vérification ne tournait jamais.
KEY_PATH = os.path.expanduser("~/.ssh/id_ed25519")


def main() -> None:
    cutoff = datetime.datetime.now() - datetime.timedelta(days=90)
    logger.info("Remove keys older than: %s", cutoff.isoformat())

    logger.info("Scans for public keys older than 90 days to flag for rotation.")
    call(
        "find /home -name 'id_rsa.pub' -mtime +90 -exec echo \"Rotate key:\" {} \\;",  # nosec B602
        shell=True,
    )

    # Vérifie que la clé privée existe et reste lisible en dérivant sa clé publique.
    if os.path.exists(KEY_PATH):
        subprocess.run(["ssh-keygen", "-y", "-f", KEY_PATH], check=False)  # noqa: S603

    logger.info("Checks for duplicate or reused SSH public keys in authorized_keys.")
    call("awk '{print $1, $2}' ~/.ssh/authorized_keys | sort | uniq -c", shell=True)  # nosec B602

    logger.info("Flags keys issued in the past based on embedded key comments or tags.")
    call(
        "find /home/*/.ssh/authorized_keys -type f -exec grep -H '2023-' {} \\;",
        shell=True,  # nosec B602
    )

    logger.info("Done")


# Aucun effet de bord à l'import : le balayage de /home ne part qu'en exécution directe.
if __name__ == "__main__":
    main()
