import { getStore } from '@netlify/blobs';
import { timingSafeEqual } from 'node:crypto';

const platforms = new Set(['youtube', 'instagram', 'facebook']);
const cleanText = (value, max = 180) => typeof value === 'string' ? value.slice(0, max) : null;
const cleanDate = value => typeof value === 'string' && Number.isFinite(Date.parse(value)) ? value.slice(0, 40) : null;
const cleanUrl = value => {
  try {
    const url = new URL(value);
    if (url.protocol !== 'https:' || url.username || url.password || !['youtube.com','www.youtube.com','youtu.be','www.instagram.com','instagram.com','facebook.com','www.facebook.com'].includes(url.hostname)) return null;
    if (['youtube.com','www.youtube.com'].includes(url.hostname) && url.pathname === '/watch' && /^[A-Za-z0-9_-]{11}$/.test(url.searchParams.get('v') || '')) return `${url.origin}/watch?v=${url.searchParams.get('v')}`;
    return `${url.origin}${url.pathname}`;
  } catch { return null; }
};

function sanitize(input) {
  if (!input || !Array.isArray(input.jobs) || !Array.isArray(input.schedule)) throw new Error('Invalid snapshot');
  // The research file is explicitly intended for public display. Accept only its public schema.
  const research = input.research;
  const list = (value, max = 8) => Array.isArray(value) ? value.slice(0, max).map(x => cleanText(x, 500)).filter(Boolean) : [];
  const publicResearch = research && Array.isArray(research.topics) && research.sources && {
    asOf: cleanText(research.asOf, 10), window: cleanText(research.window, 160), method: cleanText(research.method, 1000),
    scoring: Object.fromEntries(['breakoutVelocity','searchSaveLongevity','smallCreatorWin'].map(k=>[k,cleanText(research.scoring?.[k],300)])),
    sources: Object.fromEntries(Object.entries(research.sources).slice(0, 60).map(([key, s]) => [key, {
      date: cleanText(s.date, 10), title: cleanText(s.title, 200), type: cleanText(s.type, 200), url: /^https:\/\//.test(s.url) ? cleanText(s.url, 1000) : null
    }])),
    topics: research.topics.filter(t=>platforms.has(t.platform)).slice(0, 15).map(t=>({
      id: cleanText(t.id,80), platform: t.platform, topic: cleanText(t.topic,180), angle: cleanText(t.angle,500), why: cleanText(t.why,800),
      hooks: list(t.hooks,3), format: cleanText(t.format,300), cta: cleanText(t.cta,300), borrowedFormat: cleanText(t.borrowedFormat,300), queries: list(t.queries), sources: list(t.sources), products: list(t.products),
      scores: Object.fromEntries(['breakoutVelocity','searchSaveLongevity','smallCreatorWin'].map(k=>[k,Number.isInteger(t.scores?.[k]) && t.scores[k]>=1 && t.scores[k]<=10 ? t.scores[k] : null]))
    }))
  };
  return {
    updatedAt: cleanDate(input.updatedAt), heartbeatAt: cleanDate(input.heartbeatAt), researchDate: cleanText(input.researchDate, 10),
    enabled: input.enabled === true, timezone: 'America/New_York', research: publicResearch || null,
    schedule: input.schedule.filter(s => platforms.has(s.platform)).slice(0, 3).map(s => ({platform: s.platform, prepare: cleanText(s.prepare, 5), publish: cleanText(s.publish, 5)})),
    jobs: input.jobs.filter(j => platforms.has(j.platform)).slice(0, 30).map(j => ({
      id: cleanText(j.id, 80), platform: j.platform, title: cleanText(j.title, 120), topicId: cleanText(j.topicId, 80), date: cleanText(j.date, 10), scheduledAt: cleanDate(j.scheduledAt), publishAt: cleanDate(j.publishAt),
      status: cleanText(j.status, 40), stage: cleanText(j.stage, 40), duration: Number.isFinite(j.duration) ? j.duration : null,
      footageReady: Number.isInteger(j.footageReady) ? j.footageReady : 0, shotCount: Number.isInteger(j.shotCount) ? j.shotCount : 0, url: cleanUrl(j.url),
      events: Array.isArray(j.events) ? j.events.slice(-30).map(e => ({at: cleanDate(e.at), stage: cleanText(e.stage, 40), message: cleanText(e.message, 240)})) : []
    }))
  };
}

function authorised(request) {
  const expected = process.env.CREATOR_STATUS_SYNC_TOKEN;
  const received = request.headers.get('x-creator-status-token') || (request.headers.get('authorization') || '').replace(/^Bearer /, '');
  if (!expected || expected.length < 32) return false;
  const a = Buffer.from(expected), b = Buffer.from(received);
  return a.length === b.length && timingSafeEqual(a, b);
}

const response = (status, body) => Response.json(body, {status, headers: {'cache-control':'no-store'}});

export default async function handler(request) {
  if (!['GET','POST'].includes(request.method)) return response(405, {error:'Method not allowed'});
  if (request.method === 'POST' && !authorised(request)) return response(401, {error:'Unauthorized'});
  try {
    const store = getStore('creator-pipeline-status');
    if (request.method === 'GET') {
      const snapshot = await store.get('latest', {type:'json'});
      return snapshot ? response(200, snapshot) : response(404, {error:'No local worker snapshot yet'});
    }
    const body = await request.text();
    if (!body || Buffer.byteLength(body) > 180000) return response(400, {error:'Invalid snapshot body'});
    const data = sanitize(JSON.parse(body));
    await store.setJSON('latest', data);
    return response(200, {ok:true});
  } catch (error) {
    console.error('Creator status storage failed:', error?.name || 'Unknown error');
    return response(503, {error:'Status storage unavailable'});
  }
}
