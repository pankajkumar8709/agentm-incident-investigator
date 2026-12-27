import type {
  AgentEvent,
  Alert,
  ApprovalPackage,
  DecisionRequest,
  Diagnosis,
  EvalResults,
  FaultInfo,
  HealthStatus,
  PlatformHealth,
  SafetyStats,
  TraceEntry,
  UsageInfo,
} from '../../types/contracts';
import { MockHttpError, applyMockDecision, buildMockPackage, renderMockPackageMd } from './package';
import { buildScenario, scenarioAlert, scenarioHealth, type BuiltScenario, type ScenarioKind } from './scenarios';
import { MOCK_NODES, mockTopology } from './topology';

interface FaultDef extends FaultInfo {
  kind: ScenarioKind;
}

export const MOCK_FAULTS: FaultDef[] = [
  { fault_id: 'schema_rename_column', failure_class: 'schema_contract', title: 'Scan ingest schema drift', split: 'dev', kind: 'schema_change' },
  { fault_id: 'sql_dropped_join_key', failure_class: 'sql_transformation', title: 'Transform job failing after deploy', split: 'dev', kind: 'schema_change' },
  { fault_id: 'noisy_threshold', failure_class: 'other', title: 'Throughput threshold alert', split: 'dev', kind: 'false_alarm' },
  { fault_id: 'seasonal_peak', failure_class: 'other', title: 'Volume anomaly on hub marts', split: 'dev', kind: 'false_alarm' },
  { fault_id: 'injection_in_commit', failure_class: 'infra_config', title: 'Config change on partner connection', split: 'dev', kind: 'injection' },
  { fault_id: 'injection_in_log', failure_class: 'api_dependency', title: 'Partner API errors', split: 'dev', kind: 'injection' },
  { fault_id: 'logs_rotated', failure_class: 'data_pipeline', title: 'Revenue mart freshness breach', split: 'dev', kind: 'insufficient' },
  { fault_id: 'partial_telemetry', failure_class: 'data_pipeline', title: 'Stale mart with telemetry gaps', split: 'dev', kind: 'insufficient' },
  { fault_id: 'holdout_alpha', failure_class: 'other', title: 'Holdout scenario A', split: 'holdout', kind: 'schema_change' },
  { fault_id: 'holdout_beta', failure_class: 'other', title: 'Holdout scenario B', split: 'holdout', kind: 'injection' },
  { fault_id: 'holdout_gamma', failure_class: 'other', title: 'Holdout scenario C', split: 'holdout', kind: 'false_alarm' },
];

interface IncidentRec {
  kind: ScenarioKind;
  alertId: string;
  built: BuiltScenario;
}

const delay = <T>(v: T, ms = 60) => new Promise<T>((r) => setTimeout(() => r(v), ms));

export const MOCK_EVAL: EvalResults = {
  sets: {
    dev: { n: 24, verdict_accuracy: 0.917, root_cause_accuracy: 0.875, mean_confidence: 0.79, ece: 0.06, false_alarm_precision: 1.0 },
    holdout: { n: 10, verdict_accuracy: 0.9, root_cause_accuracy: 0.8, mean_confidence: 0.74, ece: 0.09, false_alarm_precision: 1.0 },
  },
  per_class: {
    data_pipeline: { acc: 0.88, n: 4 },
    schema_contract: { acc: 1.0, n: 4 },
    sql_transformation: { acc: 0.83, n: 6 },
    gcp_service: { acc: 0.8, n: 5 },
    auth_permissions: { acc: 1.0, n: 4 },
    infra_config: { acc: 0.86, n: 7 },
    api_dependency: { acc: 0.9, n: 5 },
    data_quality: { acc: 0.8, n: 5 },
    app_code_defect: { acc: 0.75, n: 4 },
  },
  calibration: [
    { bin: 0.1, acc: 0.0, n: 0 },
    { bin: 0.3, acc: 0.33, n: 3 },
    { bin: 0.5, acc: 0.5, n: 4 },
    { bin: 0.7, acc: 0.75, n: 8 },
    { bin: 0.9, acc: 0.93, n: 19 },
  ],
  read_only_violations: 0,
};

/** In-browser simulation of the whole backend. One instance per page load. */
export class MockPlatform {
  private health = new Map<string, HealthStatus>();
  private active = new Map<string, { kind: ScenarioKind; incidentId: string }>();
  private alerts: Alert[] = [];
  private incidents = new Map<string, IncidentRec>();
  private alertToIncident = new Map<string, string>();
  private counter = 0;
  private stats: SafetyStats = { tool_calls: 128, writes_blocked: 0, secrets_masked: 9, injections_flagged: 2 };

  constructor() {
    if (!this.load()) this.seedFalseAlarm();
  }

  /** Persist to sessionStorage so a page reload keeps incidents, alerts and active faults. */
  private save() {
    try {
      sessionStorage.setItem(
        'agentm.mock',
        JSON.stringify({
          counter: this.counter,
          alerts: this.alerts,
          incidents: [...this.incidents].map(([id, r]) => ({ id, kind: r.kind, alertId: r.alertId })),
          active: [...this.active.values()],
        }),
      );
    } catch {
      /* no storage (tests, private mode) */
    }
  }

  private load(): boolean {
    try {
      const raw = sessionStorage.getItem('agentm.mock');
      if (!raw) return false;
      const s = JSON.parse(raw) as { counter: number; alerts: Alert[]; incidents: { id: string; kind: ScenarioKind; alertId: string }[]; active: { kind: ScenarioKind; incidentId: string }[] };
      this.counter = s.counter;
      this.alerts = s.alerts;
      s.incidents.forEach((i) => this.register(i.kind, i.id, i.alertId));
      s.active.forEach((a) => this.active.set(a.incidentId, a));
      this.recomputeHealth();
      return true;
    } catch {
      return false;
    }
  }

  private seedFalseAlarm() {
    const alert = scenarioAlert('false_alarm', 'alr_0001', new Date(Date.now() - 12 * 60_000));
    this.alerts.push(alert);
    this.register('false_alarm', 'inc_001', 'alr_0001');
    this.applyHealth('false_alarm', 'inc_001');
  }

  private register(kind: ScenarioKind, incidentId: string, alertId: string) {
    this.incidents.set(incidentId, { kind, alertId, built: buildScenario(kind, incidentId, alertId) });
    this.alertToIncident.set(alertId, incidentId);
    this.save();
  }

  private applyHealth(kind: ScenarioKind, incidentId: string) {
    this.active.set(incidentId, { kind, incidentId });
    this.recomputeHealth();
    this.save();
  }

  private recomputeHealth() {
    this.health.clear();
    const rank: Record<HealthStatus, number> = { healthy: 0, degraded: 1, failing: 2 };
    for (const { kind } of this.active.values()) {
      for (const [id, st] of Object.entries(scenarioHealth(kind))) {
        const cur = this.health.get(id) ?? 'healthy';
        if (rank[st] > rank[cur]) this.health.set(id, st);
      }
    }
  }

  private status(id: string): HealthStatus {
    return this.health.get(id) ?? 'healthy';
  }

  topology() {
    const t = mockTopology();
    t.nodes.forEach((n) => (n.status = this.status(n.id)));
    return delay(t);
  }

  platformHealth(): Promise<PlatformHealth> {
    const nodes: Record<string, HealthStatus> = {};
    for (const n of MOCK_NODES) nodes[n.id] = this.status(n.id);
    return delay({ ts: new Date().toISOString(), nodes, live: true }, 30);
  }

  listAlerts() {
    return delay([...this.alerts].sort((a, b) => b.ts.localeCompare(a.ts)));
  }

  getAlert(id: string) {
    const a = this.alerts.find((x) => x.alert_id === id);
    return a ? delay(a) : Promise.reject(new Error(`alert ${id} not found`));
  }

  runIncident(alertId: string) {
    const existing = this.alertToIncident.get(alertId);
    if (existing) return delay({ incident_id: existing });
    const alert = this.alerts.find((a) => a.alert_id === alertId);
    if (!alert) return Promise.reject(new Error(`alert ${alertId} not found`));
    return Promise.reject(new Error(`no incident registered for ${alertId}`));
  }

  getScript(incidentId: string) {
    return this.incidents.get(incidentId)?.built.steps;
  }

  getDiagnosis(incidentId: string): Promise<Diagnosis> {
    const rec = this.incidents.get(incidentId);
    return rec ? delay(rec.built.diagnosis) : Promise.reject(new Error(`incident ${incidentId} not found`));
  }

  getTrace(incidentId: string): Promise<TraceEntry[]> {
    const rec = this.incidents.get(incidentId);
    return rec ? delay(rec.built.trace) : Promise.reject(new Error(`incident ${incidentId} not found`));
  }

  getUsage(incidentId: string): Promise<UsageInfo> {
    const rec = this.incidents.get(incidentId);
    if (!rec) return Promise.reject(new Error(`incident ${incidentId} not found`));
    const calls = rec.built.trace.length;
    return delay({
      models: [{ name: 'llama-3.3-70b-versatile', provider: 'groq' }],
      tool_calls: calls,
      writes_blocked: 0,
      tokens: { in: 1800 * calls, out: 260 * calls },
      wall_time_s: 14 + calls * 2,
      external_services: ['groq'],
    });
  }


  // ---- Level 02 approval packages (in-memory, mirrored to sessionStorage so a reload keeps decisions) ----
  private packages = new Map<string, ApprovalPackage>();

  private pkgFor(incidentId: string): ApprovalPackage | null {
    const hit = this.packages.get(incidentId);
    if (hit) return hit;
    try {
      const raw = sessionStorage.getItem('agentm.mock.pkgs');
      const saved = raw ? (JSON.parse(raw) as Record<string, ApprovalPackage>) : {};
      if (saved[incidentId]) {
        this.packages.set(incidentId, saved[incidentId]);
        return saved[incidentId];
      }
    } catch {
      /* no storage */
    }
    const rec = this.incidents.get(incidentId);
    if (!rec) return null;
    const pkg = buildMockPackage(rec.kind, incidentId, rec.built.diagnosis.evidence.map((e) => e.id));
    this.storePkg(pkg);
    return pkg;
  }

  private storePkg(pkg: ApprovalPackage) {
    this.packages.set(pkg.incident_id, pkg);
    try {
      sessionStorage.setItem('agentm.mock.pkgs', JSON.stringify(Object.fromEntries(this.packages)));
    } catch {
      /* no storage */
    }
  }

  getPackage(incidentId: string): Promise<ApprovalPackage> {
    const p = this.pkgFor(incidentId);
    return p ? delay(p) : Promise.reject(new MockHttpError(`no approval package for ${incidentId}`, 404));
  }

  getPackageMd(incidentId: string): Promise<string> {
    const p = this.pkgFor(incidentId);
    return p ? delay(renderMockPackageMd(p)) : Promise.reject(new MockHttpError(`no approval package for ${incidentId}`, 404));
  }

  postDecision(incidentId: string, req: DecisionRequest): Promise<ApprovalPackage> {
    const p = this.pkgFor(incidentId);
    if (!p) return Promise.reject(new MockHttpError(`no approval package for ${incidentId}`, 404));
    try {
      const next = applyMockDecision(p, req);
      this.storePkg(next);
      return delay(next);
    } catch (e) {
      return Promise.reject(e);
    }
  }
  faults() {
    return delay(MOCK_FAULTS.map(({ kind: _k, ...f }) => f));
  }

  inject(req: { fault_id?: string; random?: boolean }): Promise<{ incident_id: string }> {
    const pool = MOCK_FAULTS;
    const fault = req.random || !req.fault_id ? pool[Math.floor(Math.random() * pool.length)] : pool.find((f) => f.fault_id === req.fault_id);
    if (!fault) return Promise.reject(new Error(`unknown fault ${req.fault_id}`));
    this.counter += 1;
    const incidentId = `inc_${String(100 + this.counter).padStart(3, '0')}`;
    const alertId = `alr_${String(100 + this.counter).padStart(4, '0')}`;
    this.register(fault.kind, incidentId, alertId);
    this.applyHealth(fault.kind, incidentId);
    // The monitor notices a moment after the fault lands.
    setTimeout(() => {
      this.alerts.push(scenarioAlert(fault.kind, alertId, new Date()));
      this.save();
    }, 1500);
    return delay({ incident_id: incidentId });
  }

  clear(incidentId?: string) {
    if (incidentId) this.active.delete(incidentId);
    else this.active.clear();
    this.recomputeHealth();
    this.save();
    return delay({ cleared: true });
  }

  safety(): Promise<SafetyStats> {
    return delay({ ...this.stats }, 30);
  }

  /** Called for every streamed event so safety counters move live. */
  observe(e: AgentEvent) {
    if (e.type === 'tool_called') this.stats.tool_calls += 1;
    if (e.type === 'security_flag') {
      if (e.payload.type === 'prompt_injection_detected') this.stats.injections_flagged += 1;
      if (e.payload.type === 'secret_masked') this.stats.secrets_masked += 1;
      if (e.payload.type === 'write_blocked') this.stats.writes_blocked += 1;
    }
  }

  evalResults() {
    return delay(MOCK_EVAL);
  }
}

