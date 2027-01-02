// A presentation contract, not a second network probe or policy engine.
// /sickz remains the sole origin for outside-in exposure policy evidence.
const STATES = new Set(["ok", "warn", "fail", "unknown"]);

function externalContractReview() {
  return {
    state: "unknown",
    tone: "unknown",
    label: "Provider risk",
    summary: "External hosting · contractual evidence not verified",
    detail:
      "Homelab Tunnel/Access is not applicable. Review plan-specific SLA, RPO/RTO, GDPR (RGPD), DPA, regions/transfers, incident notification and security responsibilities. Provider status and HTTPS do not prove compliance.",
  };
}

export function exposurePolicyPresentation(
  exposure,
  { cloudflareConfirmed = false } = {},
) {
  const unknown = {
    state: "unknown",
    tone: "unknown",
    label: "Exposure ?",
    summary: "Exposure policy not verified",
    detail:
      "No current /sickz policy evidence; service reachability is a separate signal.",
  };
  // Design facts, not observations: they hold on a stale snapshot too, but any
  // observed public ingress still wins below.
  // A Cloudflare Access Default-Deny 403 never reached the origin: DENIED, not exposed.
  const edgeDenied = exposure?.cloudflare_default_deny === true;
  const publicIngressSeen =
    (exposure?.reachable === true && !edgeDenied) ||
    exposure?.cloudflare_tunnel_observed === true ||
    exposure?.cloudflare_access_observed === true;
  if (exposure?.external === false && !publicIngressSeen) {
    if (exposure.public_route === false) {
      return {
        state: "expected",
        tone: "expected",
        label: "LAN only",
        summary: "No public route by design",
        detail:
          "Internal-only service without a public hostname: /sickz has no outside-in endpoint to probe. LAN TCP and runtime evidence are the health signals.",
      };
    }
    if (exposure.skipped === true) {
      return {
        state: "expected",
        tone: "expected",
        label: "Private · LAN",
        summary: "Outside-in check skipped on LAN by design",
        detail:
          "This LAN observer never runs outside-in /sickz probes; the FastAPI Cloud observer verifies that this internal-only endpoint stays unreachable.",
      };
    }
  }
  if (!exposure || exposure.skipped === true || exposure.stale === true) {
    if (exposure?.external === true && exposure?.external_hosted === true)
      return externalContractReview();
    return unknown;
  }

  const external = exposure.external;
  const mode = exposure.tunnel_secure;
  // Backward-compatible field: old /sickz policy_status also includes
  // TrueNAS workload failure. Prefer the dedicated ingress-policy verdict.
  const policySource =
    exposure.security_policy_status ?? exposure.policy_status;
  const policy = STATES.has(policySource) ? policySource : "unknown";
  if (
    policy === "unknown" &&
    exposure.control_plane_match === true &&
    cloudflareConfirmed
  ) {
    return {
      state: "unknown",
      tone: "unknown",
      label: "Policy",
      summary: "Cloudflare configuration matches catalogue",
      detail:
        "Read-only control-plane inventory matches; outside-in enforcement has not been verified.",
    };
  }
  const publicHttpObserved =
    exposure.reachable === true && exposure.cloudflare_default_deny !== true;
  const unexpectedTunnel =
    external === false && exposure.cloudflare_tunnel_observed === true;
  const unexpectedAccess =
    external === false && exposure.cloudflare_access_observed === true;

  // A private service reached from outside, even with HTTP 401/403,
  // is a policy violation. A Cloudflare edge/Access response does not
  // prove that the protected origin was reached.
  if (
    external === false &&
    (publicHttpObserved || unexpectedTunnel || unexpectedAccess)
  ) {
    const reason = publicHttpObserved
      ? "A public HTTP endpoint answered the external observer; HTTP 401/403 does not make an internal-only endpoint private."
      : unexpectedTunnel
        ? "A public Cloudflare Tunnel route was observed for an internal-only service. Origin reachability is not proven."
        : "A Cloudflare Access application remains configured for an internal-only service. This is a configuration mismatch, not proof of a reachable origin.";
    return {
      state: "fail",
      tone: "fail",
      label: "Exposure !",
      summary: "Unexpected public exposure",
      detail: reason,
    };
  }

  if (policy === "fail") {
    return {
      state: "fail",
      tone: "fail",
      label: "Exposure !",
      summary: "Exposure policy failed",
      detail:
        "The existing /sickz policy reported a failure. Check the separate HTTP, TLS, runtime and edge evidence for its cause.",
    };
  }

  // Internal services may only claim compliant privacy when an actual
  // outside-in probe supports it. A policy declaration is not evidence.
  if (external === false) {
    if (policy === "ok" && exposure.reachable === false) {
      return {
        state: "ok",
        tone: "ok",
        label: "Private OK",
        summary: "Internal-only policy observed compliant",
        detail:
          "external=false; the outside-in probe did not reach the declared endpoint. Other undeclared routes have not been scanned.",
      };
    }
    if (policy === "warn") {
      return {
        state: "warn",
        tone: "warn",
        label: "Privacy risk",
        summary: "Internal-only exposure needs review",
        detail:
          "The existing /sickz policy reported a warning; no confirmed public ingress was inferred.",
      };
    }
    return {
      ...unknown,
      summary: "Internal-only exposure not verified",
      detail:
        "external=false is a declaration, not proof that every public ingress path is closed.",
    };
  }

  if (exposure.external_hosted === true) {
    if (exposure.cloudflare_tunnel_observed === true || policy === "warn")
      return {
        state: "warn",
        tone: "warn",
        label: "External review",
        summary: "Unexpected externally hosted routing evidence",
        detail:
          "Review observed mismatch; Vercel hosting does not require the homelab Tunnel.",
      };
    return externalContractReview();
  }

  if (external === true && mode === false) {
    return {
      state: "warn",
      tone: "warn",
      label: "Direct · Risk",
      summary: "Direct public exposure explicitly declared",
      detail:
        "tunnelSecure=false allows a direct Internet entry point. It is an acknowledged security debt, even when the service is available.",
    };
  }

  if (external === true && mode === true) {
    if (policy === "ok" && cloudflareConfirmed) {
      return {
        state: "ok",
        tone: "ok",
        label: "Protected",
        summary: "Cloudflare ingress policy verified",
        detail:
          "External exposure is declared behind a Tunnel and the existing /sickz policy verified its Access requirements. Not proof of application health.",
      };
    }
    if (policy === "warn") {
      return {
        state: "warn",
        tone: "warn",
        label: "Access review",
        summary: "Protected public exposure needs review",
        detail:
          "The /sickz policy reports a warning for the declared Cloudflare protected service.",
      };
    }
    return {
      ...unknown,
      summary: "Cloudflare policy verification incomplete",
      detail:
        "A declared Tunnel alone does not prove Access protection; Cloudflare control-plane evidence is incomplete or absent.",
    };
  }

  return {
    ...unknown,
    summary: "Public exposure security mode undeclared",
    detail:
      "The catalogue must explicitly declare whether external access uses Cloudflare Tunnel/Access or an approved direct exception.",
  };
}
