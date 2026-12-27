"""Virtax adapter interface. No fake Point IDs, no invented proof.

Real forking needs a Virtax host (see README host gate) and a Point ID issued
by Virtax for a captured snapshot. Config comes from the environment only:

  VIRTAX_API_URL   base URL of the Virtax API on the host
  VIRTAX_POINT_ID  Point ID returned by Virtax when the snapshot was taken
  VIRTAX_API_KEY   optional bearer key (never commit a real value)

Without them, only the dry-run plan is available and it is labelled
NOT VIRTAX PROOF. The HTTP adapter refuses to guess endpoint shapes: it
executes only if VIRTAX_ALLOW_UNVERIFIED_API=1, and even then the endpoint
mapping must be verified against the Virtax docs on the target host first.
"""
import json
import os
import urllib.request
from dataclasses import dataclass
from typing import Protocol

NOT_PROOF = "NOT VIRTAX PROOF"


@dataclass
class VirtaxConfig:
    api_url: str | None = None
    point_id: str | None = None
    api_key: str | None = None

    @classmethod
    def from_env(cls, env=None):
        env = os.environ if env is None else env
        return cls(env.get("VIRTAX_API_URL") or None,
                   env.get("VIRTAX_POINT_ID") or None,
                   env.get("VIRTAX_API_KEY") or None)

    def missing(self):
        return [name for name, val in
                (("VIRTAX_API_URL", self.api_url), ("VIRTAX_POINT_ID", self.point_id))
                if not val]


class VirtaxAdapter(Protocol):
    def fork(self, label: str) -> dict: ...
    def plan(self, trace_name: str) -> dict: ...


class DryRunAdapter:
    """Prints what a real run would do. Executes nothing on Virtax."""

    def __init__(self, config: VirtaxConfig):
        self.config = config

    def plan(self, trace_name: str) -> dict:
        return {
            "mode": "dry-run",
            "proof": NOT_PROOF,
            "point_id": self.config.point_id or "<unset: set VIRTAX_POINT_ID from Virtax>",
            "api_url": self.config.api_url or "<unset: set VIRTAX_API_URL>",
            "missing_env": self.config.missing(),
            "steps": [
                "fork Point -> branch A, deploy cart v1, replay trace, record responses",
                "fork same Point -> branch B, deploy cart v2, replay identical trace",
                "canonical-compare A vs B, report first divergence + isolation marker",
            ],
            "trace": trace_name,
        }

    def fork(self, label: str) -> dict:
        raise RuntimeError(f"dry-run adapter cannot fork ({NOT_PROOF})")


class HttpVirtaxAdapter:
    """HTTP adapter skeleton, gated until endpoint mapping is verified."""

    def __init__(self, config: VirtaxConfig, env=None):
        env = os.environ if env is None else env
        missing = config.missing()
        if missing:
            raise RuntimeError(f"missing env: {', '.join(missing)}; no Point ID is invented")
        if env.get("VIRTAX_ALLOW_UNVERIFIED_API") != "1":
            raise RuntimeError(
                "endpoint mapping not verified against Virtax docs on this host; "
                "set VIRTAX_ALLOW_UNVERIFIED_API=1 only after verifying it")
        self.config = config

    def fork(self, label: str) -> dict:
        # Endpoint shape is a placeholder pending doc verification on the host.
        req = urllib.request.Request(
            f"{self.config.api_url.rstrip('/')}/points/{self.config.point_id}/fork",
            method="POST", data=json.dumps({"label": label}).encode(),
            headers={"Content-Type": "application/json",
                     **({"Authorization": f"Bearer {self.config.api_key}"}
                        if self.config.api_key else {})})
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read())

    def plan(self, trace_name: str) -> dict:
        return DryRunAdapter(self.config).plan(trace_name) | {"mode": "http"}
