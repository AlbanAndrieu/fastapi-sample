// Private OWNER-only evidence views: the caller verifies session capabilities.
import { installCryptoEvidenceOverview } from "./api-crypto-evidence.js";
import { installServiceVersionOverview } from "./api-service-version-evidence.js";

export function installOwnerEvidenceOverviews() {
  installServiceVersionOverview();
  installCryptoEvidenceOverview();
}
