import http from 'k6/http';
import exec from 'k6/execution';
import { Gauge } from 'k6/metrics';

export const BASE = __ENV.BASE_URL || 'http://edge:80';
const JSON_HEADERS = { 'Content-Type': 'application/json' };
const SCALE = Number(__ENV.K6_SCALE || 1);
export const targetRps = new Gauge('target_rps'); // the overview dashboard draws this as the target line

// 302 (redirect) and 201 (create) are the only successes; 5xx from the edge show as expected_response=false
http.setResponseCallback(http.expectedStatuses(302, 201));

// open arrival model, one scenario per test. maxVUs is bounded (~370 KB per VU, k6 gets 2 GiB) so k6 is not
// OOM-killed: when it is reached k6 reports dropped_iterations, which marks the run invalid.
const pool = { preAllocatedVUs: 1000, maxVUs: 2000, timeUnit: '1s' };

// [[rate, seconds], ...] as flat steps (1 s ramp between them); rateAt(elapsed) feeds the target_rps gauge and the step tag
function steps(list) {
  const stages = []; const edges = []; let t = 0;
  list.forEach(([rate, sec]) => {
    const d = Math.max(2, Math.round(sec * SCALE));
    stages.push({ target: rate, duration: '1s' }, { target: rate, duration: `${d - 1}s` });
    t += d; edges.push([t, rate]);
  });
  return {
    scenario: { executor: 'ramping-arrival-rate', startRate: list[0][0], stages, ...pool },
    rateAt: (e) => (edges.find(([end]) => e < end) || edges[edges.length - 1])[1],
  };
}

const TEST = __ENV.TEST || 'load';
let p;
const thresholds = {};
if (TEST === 'load') p = steps([[Number(__ENV.TARGET_RPS || 500), 180]]);
else if (TEST === 'stress') p = steps([200, 500, 1000, 2000, 4000, 8000].map((r) => [r, 60]));
else if (TEST === 'spike') p = steps([[200, 60], [2000, 30], [200, 120]]);
else if (TEST === 'soak') p = steps([[300, 1800]]);
else if (TEST === 'breakpoint') {
  const d = Math.max(2, Math.round(600 * SCALE));
  p = {
    scenario: { executor: 'ramping-arrival-rate', startRate: 100, stages: [{ target: 20000, duration: `${d}s` }], ...pool },
    rateAt: (e) => 100 + (19900 * e) / d,
  };
  // cumulative over the run, so abort comes later than the true knee: the Prometheus time series locate the knee
  thresholds.http_req_duration = [{ threshold: 'p(95)<50', abortOnFail: true, delayAbortEval: '10s' }];
  thresholds.http_req_failed = [{ threshold: 'rate<0.01', abortOnFail: true, delayAbortEval: '10s' }];
} else throw new Error(`unknown TEST ${TEST}`);

// no `url` system tag: every short code would be its own series (1,000 per metric), which costs k6 CPU and memory
const systemTags = ['status', 'method', 'name', 'expected_response', 'scenario', 'error_code'];
export const options = { scenarios: { [TEST]: p.scenario }, thresholds, systemTags, discardResponseBodies: true, summaryTrendStats: ['avg', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'] };

export function setup() {
  const codes = [];
  for (let i = 0; i < 1000; i++) {
    const r = http.post(`${BASE}/api/links`, JSON.stringify({ url: `https://example.org/k6/${i}` }), { headers: JSON_HEADERS, responseType: 'text' }); // the code is read from the body
    if (r.status === 201) codes.push(r.json('code'));
  }
  if (codes.length < 1000) throw new Error(`setup created only ${codes.length} links`);
  return { codes };
}

// 100:1 redirect to create; key popularity skewed to a few hot codes (cache-friendly)
export function run(data) {
  const rate = p.rateAt((Date.now() - exec.scenario.startTime) / 1000);
  targetRps.add(rate);
  const tags = TEST === 'stress' ? { step: String(rate) } : {}; // per-step series; a tag on the ramp would be one series per rate
  if (Math.random() < 0.01) {
    http.post(`${BASE}/api/links`, JSON.stringify({ url: `https://example.org/new/${Date.now()}-${Math.random()}` }), { headers: JSON_HEADERS, tags: { ...tags, name: 'create' } });
    return;
  }
  const code = data.codes[Math.floor(1000 * Math.random() ** 3)];
  http.get(`${BASE}/${code}`, { redirects: 0, tags: { ...tags, name: 'redirect' } });
}
