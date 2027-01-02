// Tahakom MLOps course v6.7
// 50 rps against the gateway route while the rollout steps through its weights. Every analysis reads this
// traffic, so it runs through Steps 2-4 (60 min; -e DURATION=20m for less).
//   k6 run -e URL=http://<gateway>/v1/predict k6/canary.js
import http from 'k6/http';
export const options = { scenarios: { steady: { executor: 'constant-arrival-rate', rate: 50, timeUnit: '1s',
  duration: __ENV.DURATION || '60m', preAllocatedVUs: 50 } } };
const texts = ['I lost my card', 'my transfer of 300 SAR failed', 'فقدت بطاقة مدى', 'is there an outage in Jeddah'];
export default function () {
  http.post(__ENV.URL, JSON.stringify({ texts: [texts[Math.floor(Math.random() * texts.length)]] }),
    { headers: { 'Content-Type': 'application/json' } });
}
