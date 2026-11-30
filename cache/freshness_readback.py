"""Bind public readback to the installed-reader acceptance for this Pages run."""
from hashlib import sha256


IDENTITY_FIELDS = ("indexSha256", "freshnessSha256", "freshnessSignatureSha256", "issuedAt", "expiresAt")


def publication_identity(index, statement, signature, window):
    return {
        "indexSha256": sha256(index).hexdigest(),
        "freshnessSha256": sha256(statement).hexdigest(),
        "freshnessSignatureSha256": sha256(signature).hexdigest(),
        "issuedAt": window["issuedAt"],
        "expiresAt": window["expiresAt"],
    }


def approved_editions(report, commit, revision):
    if report is None and revision is None:
        return None
    if (not isinstance(report, dict) or revision is None or type(report.get("schema")) is not int
            or report["schema"] != 1 or report.get("sourceCommit") != commit
            or report.get("state") != "SIGNED_CANDIDATE_NOT_YET_DEPLOYED"
            or not isinstance(report.get("v1"), dict) or report["v1"].get("revision") != revision):
        raise ValueError("SIGNED_FRESHNESS_CANDIDATE_REQUIRED_FOR_DEPLOYMENT")
    editions = report.get("knowledge")
    if (not isinstance(editions, dict) or set(editions) != {"v2", "v3"}
            or any(not isinstance(claim, dict) or claim.get("revision") != revision for claim in editions.values())):
        raise ValueError("SIGNED_FRESHNESS_CANDIDATE_REQUIRED_FOR_DEPLOYMENT")
    return editions


def require_publication_identity(edition, approved, observed):
    if observed != {field: approved.get(field) for field in IDENTITY_FIELDS}:
        raise ValueError(f"PUBLISHED_FRESHNESS_CANDIDATE_MISMATCH: {edition}")
