// Attente bornée du déploiement FastAPI Cloud avant de conclure à une dérive.
// Le smoke post-fusion démarre souvent avant que Cloud ait fini de déployer
// (16/12/2026 : UI 1.72.0 pour une source 1.73.0, master rouge à tort).

export function compareVersions(left, right) {
  const a = left.split(".").map(Number);
  const b = right.split(".").map(Number);
  for (let i = 0; i < 3; i += 1) {
    if (a[i] !== b[i]) return a[i] < b[i] ? -1 : 1;
  }
  return 0;
}

// Une version servie plus récente que la source veut dire que la production a
// déjà dépassé ce commit : ce n'est pas une dérive.
export async function waitForDeployedVersion(
  readVersion,
  { expected, waitMs, pollMs, sleep, now = Date.now },
) {
  const deadline = now() + waitMs;
  for (;;) {
    const deployed = await readVersion();
    if (compareVersions(deployed, expected) >= 0) return deployed;
    if (now() + pollMs > deadline) {
      throw new Error(
        `Production deployment drift: UI reports ${deployed}, but source declares ${expected}`,
      );
    }
    console.log(`Production UI still at ${deployed}, waiting for ${expected}`);
    await sleep(pollMs);
  }
}
