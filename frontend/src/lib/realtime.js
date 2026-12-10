'use client';

import { WS_URL, getSession } from './api';

/**
 * One WebSocket per tab (realtime.md): auth on the first frame, pong every ping, resume from the
 * last event id after a reconnect, job subscriptions re-sent on reconnect.
 */
class Realtime {
  constructor() {
    this.ws = null;
    this.handlers = new Set();
    this.statusHandlers = new Set();
    this.jobs = new Set();
    this.queue = [];
    this.lastEventId = 0;
    this.status = 'idle';
    this.retry = 0;
    this.timer = 0;
    this.wanted = false;
  }

  setStatus(s) {
    this.status = s;
    this.statusHandlers.forEach((fn) => fn(s));
  }

  connect() {
    this.wanted = true;
    if (typeof window === 'undefined' || this.ws) return;
    const session = getSession();
    if (!session) return;
    this.setStatus('connecting');
    const ws = new WebSocket(WS_URL);
    this.ws = ws;
    ws.onopen = () => ws.send(JSON.stringify({ type: 'auth', token: session.token }));
    ws.onmessage = (ev) => {
      let msg;
      try {
        msg = JSON.parse(ev.data);
      } catch {
        return;
      }
      if (msg.type === 'ping') {
        ws.send(JSON.stringify({ type: 'pong' }));
        return;
      }
      if (msg.type === 'auth.ok') {
        this.retry = 0;
        this.setStatus('open');
        if (this.lastEventId) ws.send(JSON.stringify({ type: 'resume', last_event_id: this.lastEventId }));
        this.jobs.forEach((id) => ws.send(JSON.stringify({ type: 'job.subscribe', job_id: id })));
        this.queue.splice(0).forEach((f) => ws.send(JSON.stringify(f)));
        return;
      }
      if (typeof msg.event_id === 'number') this.lastEventId = Math.max(this.lastEventId, msg.event_id);
      this.handlers.forEach((fn) => fn(msg));
    };
    ws.onclose = (ev) => {
      this.ws = null;
      if (ev.code === 4401) {
        this.setStatus('unauthorized');
        return;
      }
      this.setStatus('closed');
      if (!this.wanted) return;
      const delay = Math.min(15000, 600 * 2 ** this.retry++) * (0.75 + Math.random() * 0.5);
      clearTimeout(this.timer);
      this.timer = setTimeout(() => this.connect(), delay);
    };
  }

  disconnect() {
    this.wanted = false;
    clearTimeout(this.timer);
    this.ws?.close();
    this.ws = null;
    this.jobs.clear();
    this.lastEventId = 0;
    this.setStatus('idle');
  }

  send(frame) {
    if (this.ws && this.status === 'open') this.ws.send(JSON.stringify(frame));
    else {
      this.queue.push(frame);
      this.connect();
    }
  }

  subscribeJob(id) {
    if (!id) return;
    this.jobs.add(id);
    if (this.status === 'open') this.ws.send(JSON.stringify({ type: 'job.subscribe', job_id: id }));
    else this.connect();
  }

  on(fn) {
    this.handlers.add(fn);
    return () => this.handlers.delete(fn);
  }

  onStatus(fn) {
    this.statusHandlers.add(fn);
    fn(this.status);
    return () => this.statusHandlers.delete(fn);
  }
}

export const realtime = typeof window !== 'undefined' ? (window.__ebRealtime ||= new Realtime()) : null;
