// Tahakom MLOps course v6.5
// k6 alternative to bench/load.py (same texts, closed loop):
//   k6 run -e TARGET=ray -e URL=http://localhost:8000 -e VUS=16 k6/load.js
import http from 'k6/http';
import { check } from 'k6';

const texts = ['I lost my card', 'my transfer of 300 SAR failed', 'فقدت بطاقة مدى', 'is there an outage in Jeddah'];
export const options = { vus: Number(__ENV.VUS || 8), duration: __ENV.DURATION || '30s',
  thresholds: { http_req_duration: ['p(99)<50'], http_req_failed: ['rate<0.01'] } };

export default function () {
  const t = texts[Math.floor(Math.random() * texts.length)];
  const target = __ENV.TARGET || 'ref';
  let path = '/v1/predict', body = { texts: [t] };
  if (target === 'ray') { path = '/'; body = { text: t }; }
  if (target === 'triton' || target === 'kserve') {
    path = '/v2/models/icop_intent/infer';
    body = { inputs: [{ name: 'TEXT', shape: [1, 1], datatype: 'BYTES', data: [t] }] };
  }
  const r = http.post(`${__ENV.URL}${path}`, JSON.stringify(body), { headers: { 'Content-Type': 'application/json' } });
  check(r, { '200': (x) => x.status === 200 });
}
