"""GCP-shaped cloud emulation (IAM, quotas, service status, audit). Emulated; enforced on every call."""
from __future__ import annotations

import yaml

from .config import Env, append_jsonl, read_json, write_json_atomic, iso
from .logging_utils import Telemetry

DOMAIN = "fedex-sim.iam"
ROLES = {
    "roles/bigquery.dataEditor": ["bigquery.tables.insert", "bigquery.tables.getData", "bigquery.tables.updateData",
                                  "bigquery.tables.create", "bigquery.tables.delete"],
    "roles/bigquery.dataViewer": ["bigquery.tables.getData"],
    "roles/bigquery.jobUser": ["bigquery.jobs.create"],
    "roles/storage.objectViewer": ["storage.objects.get", "storage.objects.list"],
    "roles/partnerapi.rateReader": ["partnerapi.rates.read"],
    "roles/composer.worker": ["composer.environments.executeAirflowCommand"],
}
SERVICE_ACCOUNTS = {
    f"sa-ingest@{DOMAIN}": ["roles/bigquery.dataEditor", "roles/bigquery.jobUser", "roles/storage.objectViewer",
                            "roles/partnerapi.rateReader"],
    f"sa-transform@{DOMAIN}": ["roles/bigquery.dataEditor", "roles/bigquery.jobUser"],
    f"sa-orchestrator@{DOMAIN}": ["roles/composer.worker", "roles/bigquery.jobUser"],
    f"sa-monitor@{DOMAIN}": ["roles/bigquery.dataViewer", "roles/bigquery.jobUser"],
}
SERVICES = ("bigquery", "storage", "composer", "partnerapi")
DEFAULT_QUOTAS = {"bigquery_queries_per_hour": {"limit": 600, "window": "hour", "service": "bigquery"},
                  "bigquery_rows_inserted_per_day": {"limit": 60000, "window": "day", "service": "bigquery"}}


class CloudError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code, self.message = code, message


class Cloud:
    def __init__(self, env: Env, tel: Telemetry):
        self.env, self.tel = env, tel
        self.usage_path = env.paths.p("state", "quota_usage.json")

    # ---- state files -------------------------------------------------
    def reset(self):
        p = self.env.paths
        write_json_atomic(p.iam, {"roles": ROLES, "service_accounts": {
            sa: {"roles": roles, "disabled": False} for sa, roles in SERVICE_ACCOUNTS.items()}, "updated_at": self.env.now_iso()})
        now = self.env.now_iso()
        write_json_atomic(p.service_status, {"services": {
            s: {"status": "OK", "since": now, "message": "", "history": [{"ts": now, "status": "OK"}]} for s in SERVICES}})
        write_json_atomic(self.usage_path, {})

    def iam(self) -> dict:
        return read_json(self.env.paths.iam, {}) or {}

    def quotas(self) -> dict:
        try:
            q = yaml.safe_load((self.env.paths.config_repo / "quotas.yaml").read_text(encoding="utf-8")) or {}
            return q.get("quotas") or DEFAULT_QUOTAS
        except (OSError, yaml.YAMLError):
            return DEFAULT_QUOTAS

    def service_status(self) -> dict:
        return (read_json(self.env.paths.service_status, {}) or {}).get("services", {})

    # ---- enforcement -------------------------------------------------
    def _deny(self, principal, method, resource, code, detail, service):
        self.tel.audit(principal, method, resource, code, detail)
        self.tel.log("cloud", "ERROR", f"{code}: {detail}", principal=principal, method=method,
                     resource=resource, error_type=code)
        raise CloudError(code, detail)

    def check(self, principal: str, permission: str, resource: str, service: str = "bigquery",
              quota: str | None = None, units: int = 1) -> None:
        """Enforce service health, IAM and quota; writes an audit event either way."""
        st = self.service_status().get(service, {})
        if st.get("status", "OK") in ("UNAVAILABLE", "OUTAGE"):
            self._deny(principal, permission, resource, "UNAVAILABLE",
                       f"The service {service}.googleapis.com is currently unavailable. {st.get('message', '')}".strip(), service)
        iam = self.iam()
        sa = iam.get("service_accounts", {}).get(principal)
        if sa is None or sa.get("disabled"):
            self._deny(principal, permission, resource, "PERMISSION_DENIED",
                       f"Service account {principal} is disabled or does not exist", service)
        perms = {p for r in sa.get("roles", []) for p in iam.get("roles", {}).get(r, [])}
        if permission not in perms:
            self._deny(principal, permission, resource, "PERMISSION_DENIED",
                       f"Permission '{permission}' denied on resource '{resource}' (or it may not exist).", service)
        if quota:
            self.consume(quota, units, principal, permission, resource)
        self.tel.audit(principal, permission, resource, "OK", "")

    def _window_key(self, window: str) -> str:
        n = self.env.now()
        return n.strftime("%Y-%m-%dT%H") if window == "hour" else n.strftime("%Y-%m-%d")

    def consume(self, quota: str, units: int, principal="", method="", resource="") -> None:
        qs = self.quotas()
        if quota not in qs:
            return
        spec = qs[quota]
        usage = read_json(self.usage_path, {}) or {}
        cur = usage.get(quota, {})
        key = self._window_key(spec.get("window", "day"))
        used = cur.get("used", 0) if cur.get("window_key") == key else 0
        if used + units > spec["limit"]:
            self._deny(principal, method, resource, "RESOURCE_EXHAUSTED",
                       f"Quota exceeded: '{quota}' limit {spec['limit']} per {spec.get('window', 'day')} (used {used}).",
                       spec.get("service", "bigquery"))
        usage[quota] = {"window_key": key, "used": used + units}
        write_json_atomic(self.usage_path, usage)

    def _usage(self) -> dict[str, tuple[int, int, float]]:
        usage = read_json(self.usage_path, {}) or {}
        out = {}
        for name, spec in self.quotas().items():
            cur = usage.get(name, {})
            used = cur.get("used", 0) if cur.get("window_key") == self._window_key(spec.get("window", "day")) else 0
            out[name] = (used, spec["limit"], round(100.0 * used / max(1, spec["limit"]), 2))
        return out

    def quota_pcts(self) -> dict[str, float]:
        return {k: v[2] for k, v in self._usage().items()}

    def sample_quotas(self) -> dict[str, float]:
        out = {}
        for name, (used, limit, pct) in self._usage().items():
            out[name] = pct
            append_jsonl(self.env.paths.quotas, {"ts": self.env.now_iso(), "quota": name, "used": used,
                                                 "limit": limit, "used_pct": pct})
            self.tel.metric("quota_used_pct", pct, quota=name)
        return out

    # ---- helpers for chaos / tests ----------------------------------
    def set_service_status(self, service: str, status: str, message: str = "") -> None:
        d = read_json(self.env.paths.service_status, {}) or {"services": {}}
        s = d["services"].setdefault(service, {"history": []})
        s.update(status=status, since=self.env.now_iso(), message=message)
        s["history"].append({"ts": self.env.now_iso(), "status": status})
        write_json_atomic(self.env.paths.service_status, d)
