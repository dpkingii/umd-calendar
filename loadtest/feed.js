import http from "k6/http";
import { check } from "k6";

// The target is hard-coded so this can't be pointed at the live site, which Vercel doesn't allow.
const BASE = "http://127.0.0.1:8001";

const FEEDS = [
  // the site's defaults
  "alerts=&hour=9&cats=break,finals,classes&terms=fall,spring",
  // defaults with two reminders
  "alerts=7,1&hour=9&cats=break,finals,classes&terms=fall,spring",
  // everything, with the most reminders the site offers
  "alerts=14,7,3,1,0&hour=9&cats=break,finals,classes,other&terms=fall,winter,spring,summer",
];

export const options = {
  vus: Number(__ENV.VUS || 10),
  duration: __ENV.DURATION || "30s",
  summaryTrendStats: ["avg", "med", "p(95)", "p(99)", "max"],
  thresholds: { http_req_failed: ["rate==0"], checks: ["rate==1"] },
};

export default function () {
  const feed = FEEDS[(__VU + __ITER) % FEEDS.length];
  const res = http.get(`${BASE}/api/feed.ics?${feed}&sub=loadtest-${__VU}-${__ITER}`, {
    tags: { name: "feed" },
  });
  check(res, {
    "status is 200": (r) => r.status === 200,
    "body is a complete calendar": (r) =>
      r.body.startsWith("BEGIN:VCALENDAR") && r.body.trimEnd().endsWith("END:VCALENDAR"),
  });
}
