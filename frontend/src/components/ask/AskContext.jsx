'use client';

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import { api } from '../../lib/api';
import { realtime } from '../../lib/realtime';
import { useApi } from '../../lib/hooks';
import { useToast } from '../app/kit';
import { useWorkspace } from '../app/workspace';
import { EMPTY, branch, childrenOf, newId } from './tree';

const Ctx = createContext(null);
export const useAsk = () => useContext(Ctx);

/**
 * Everything the Ask AI screen shares: the chats open in this tab (several can answer at once), the
 * socket frames that drive them, the history list, and the project a chat belongs to.
 * URL: ?c=<chat uuid> always (a chat is named before its first message), ?p=<project> for a new chat
 * started inside a project, ?molecule= / ?job= / ?run= for the result the chat is about.
 */
export function AskProvider({ children }) {
  const params = useSearchParams();
  const router = useRouter();
  const toast = useToast();
  const { projects, project: activeProject } = useWorkspace();
  const sessions = useApi('/chat/sessions');
  const sid = params.get('c');
  const [pref, setPref] = useState(null); // the agent mode a new chat starts in: the last one the user chose
  const projectParam = params.get('p');
  const [chats, setChats] = useState({});
  const [status, setStatus] = useState('idle');
  const subject = params.get('molecule') ? { kind: 'molecule', id: params.get('molecule') } : params.get('job') ? { kind: 'job', id: params.get('job') } : params.get('run') ? { kind: 'prediction_run', id: params.get('run') } : params.get('dock') ? { kind: 'docking_job', id: params.get('dock') } : null;

  const patch = useCallback((id, fn) => setChats((all) => ({ ...all, [id]: fn({ ...EMPTY, ...all[id] }) })), []);
  const chat = { ...EMPTY, ...chats[sid] };
  useEffect(() => { try { const m = localStorage.getItem('ask.agentMode'); if (['normal', 'plan', 'auto'].includes(m)) setPref(m); } catch {} }, []);
  const chatsRef = useRef(chats); // the socket handler is registered once; it reads the latest chats here
  chatsRef.current = chats;
  const stick = useRef(true);

  // Every chat has its own UUID from the start (in the URL), so frames can never land in the wrong chat.
  useEffect(() => {
    if (!sid) {
      const q = new URLSearchParams(params.toString());
      const id = newId();
      patch(id, (c) => ({ ...c, rows: [] }));
      q.set('c', id);
      router.replace(`/app/ask?${q.toString()}`);
    }
  }, [sid]); // eslint-disable-line react-hooks/exhaustive-deps

  // The project picker in the header changed: open a new chat in that project (its own chats are in the history list).
  const lastProject = useRef(activeProject?.id || null);
  useEffect(() => {
    const now = activeProject?.id || null;
    const before = lastProject.current;
    lastProject.current = now;
    if (!before || !now || before === now) return;
    const id = newId();
    patch(id, (c) => ({ ...c, rows: [] }));
    router.push(`/app/ask?c=${id}&p=${now}`);
  }, [activeProject?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const load = useCallback(async (id) => {
    try {
      const rows = await api(`/chat/sessions/${id}/messages`);
      patch(id, (c) => ({ ...c, rows }));
    } catch (err) {
      patch(id, (c) => ({ ...c, rows: [], error: err.status === 404 ? null : err }));
    }
  }, [patch]);

  useEffect(() => { if (sid && !chats[sid]?.rows && !chats[sid]?.busy) load(sid); }, [sid]); // eslint-disable-line react-hooks/exhaustive-deps
  // A turn may still be running on the server (the page was closed, reloaded or opened on another device):
  // show what it has done so far, and fetch the stored answer the moment it ends.
  useEffect(() => {
    if (!sid) return undefined;
    let stop = false;
    let timer = 0;
    const look = async () => {
      let st;
      try { st = await api(`/chat/sessions/${sid}/state`); } catch { return; }
      if (stop) return;
      const mine = chatsRef.current[sid];
      if (st.working) {
        if (!mine?.busy || mine.fromServer) {
          patch(sid, (c) => ({ ...c, busy: true, fromServer: true, approvals: st.approvals || [], question: st.question || null, jobs: st.jobs || [],
            live: { parent: c.live?.parent ?? null, user: st.text, a: { content: '', steps: st.steps || [], startedAt: Date.parse(st.since) || Date.now() } } }));
        }
        timer = setTimeout(look, 3000);
      } else if (mine?.fromServer) {
        const rows = await api(`/chat/sessions/${sid}/messages`).catch(() => null);
        if (!stop) patch(sid, (c) => ({ ...c, busy: false, fromServer: false, live: null, rows: rows || c.rows, error: st.interrupted ? { message: 'This answer was interrupted. Send your message again to continue.' } : c.error }));
        sessions.reload();
      } else if (st.interrupted && mine?.rows?.length) {
        patch(sid, (c) => (c.error ? c : { ...c, error: { message: 'The last answer was interrupted. Send your message again to continue.' } }));
      }
    };
    look();
    const onShow = () => { if (document.visibilityState === 'visible') { clearTimeout(timer); look(); } };
    document.addEventListener('visibilitychange', onShow);
    return () => { stop = true; clearTimeout(timer); document.removeEventListener('visibilitychange', onShow); };
  }, [sid]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => realtime?.onStatus(setStatus), []);
  useEffect(() => { realtime?.connect(); }, []);
  // Back to this tab: catch up on anything done elsewhere while it was hidden (a deleted chat, a new title).
  useEffect(() => {
    const onShow = () => {
      if (document.visibilityState !== 'visible') return;
      sessions.reload();
      const c = chatsRef.current[sid];
      if (sid && c?.rows && !c.busy) load(sid);
    };
    document.addEventListener('visibilitychange', onShow);
    return () => document.removeEventListener('visibilitychange', onShow);
  }, [sid, load]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const off = realtime?.on((f) => {
      const id = f.session_id;
      if (f.type === 'error') { // not addressed to a chat (e.g. rate limit): release every chat still waiting
        setChats((all) => Object.fromEntries(Object.entries(all).map(([k, c]) => [k, c.busy ? { ...c, busy: false, live: null, error: { message: f.message } } : c])));
        return;
      }
      if (!id || !f.type?.startsWith('chat.')) return;
      if (f.type === 'chat.token') {
        patch(id, (c) => (c.live ? { ...c, live: { ...c.live, a: { ...c.live.a, content: c.live.a.content + f.text } } } : c));
      } else if (f.type === 'chat.tool_call') {
        // Text written before a tool call is the model narrating its work: it goes under Thinking.
        patch(id, (c) => {
          if (!c.live) return c;
          const a = c.live.a;
          const steps = [...a.steps, ...(a.content.trim() ? [{ kind: 'note', text: a.content.trim() }] : []), { kind: 'tool', tool: f.tool }];
          return { ...c, live: { ...c.live, a: { ...a, content: '', steps } } };
        });
      } else if (f.type === 'chat.plan') {
        // The agent's own task list: one plan step, replaced in place as items are checked off.
        patch(id, (c) => {
          if (!c.live) return c;
          const a = c.live.a;
          const rest = a.steps.filter((s) => s.kind !== 'plan');
          const at = a.steps.findIndex((s) => s.kind === 'plan');
          const plan = { kind: 'plan', items: f.items };
          const steps = at < 0 ? [...a.steps, plan] : [...rest.slice(0, at), plan, ...rest.slice(at)];
          return { ...c, live: { ...c.live, a: { ...a, steps } } };
        });
      } else if (f.type === 'chat.approval') {
        // The agent wants to act and is waiting: the card carries exactly what an approval will cover.
        patch(id, (c) => ({ ...c, approvals: [...(c.approvals || []).filter((a) => JSON.stringify(a.full_args) !== JSON.stringify(f.full_args) || a.tool !== f.tool), { tool: f.tool, title: f.title, args: f.args, full_args: f.full_args }] }));
      } else if (f.type === 'chat.job') {
        patch(id, (c) => ({ ...c, jobs: [...(c.jobs || []).filter((j) => j.job_id !== f.job_id), { job_id: f.job_id, what: f.what }] }));
      } else if (f.type === 'chat.question') {
        patch(id, (c) => ({ ...c, question: { question: f.question, options: f.options || [] } }));
      } else if (f.type === 'chat.memory') {
        patch(id, (c) => ({ ...c, memoryNote: { saved: f.saved || [], forgotten: f.forgotten || [] } }));
      } else if (f.type === 'chat.reset') {
        patch(id, (c) => {
          if (!c.live) return c;
          const a = c.live.a;
          const step = f.reason === 'unverified' ? [{ kind: 'check' }] : f.reason === 'retry' ? [{ kind: 'retry' }] : a.content.trim() ? [{ kind: 'note', text: a.content.trim() }] : [];
          return { ...c, live: { ...c.live, a: { ...a, content: '', steps: [...a.steps, ...step] } } };
        });
      } else if (f.type === 'chat.done' && f.text !== undefined) {
        // the tab that asked: the answer arrives with its stored Thinking steps
        patch(id, (c) => ({ ...c, busy: false, steered: null, live: c.live ? { ...c.live, a: { ...c.live.a, content: f.text, steps: f.steps || c.live.a.steps, thought_ms: f.thought_ms, done: true } } : null }));
        api(`/chat/sessions/${id}/messages`).then((rows) => patch(id, (c) => ({ ...c, rows, live: null }))).catch(() => patch(id, (c) => ({ ...c, live: null })));
        sessions.reload();
      } else if (f.type === 'chat.done') {
        // another tab or device finished a turn: refresh the list, and this chat if it is open here
        sessions.reload();
        const c = chatsRef.current[id];
        if (c?.rows && !c.busy) api(`/chat/sessions/${id}/messages`).then((rows) => patch(id, (x) => (x.busy ? x : { ...x, rows }))).catch(() => {});
      } else if (f.type === 'chat.error') {
        patch(id, (c) => ({ ...c, busy: false, live: null, error: { message: f.message } }));
        load(id);
      }
    });
    return off;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const kids = useMemo(() => childrenOf(chat.rows), [chat.rows]);
  const path = useMemo(() => branch(kids, chat.sel), [kids, chat.sel]);
  // While a turn runs, show the branch up to the message it continues, then the live exchange.
  const shown = chat.live ? path.slice(0, chat.live.parent ? path.findIndex((p) => p.m.id === chat.live.parent) + 1 : 0) : path;

  const session = (sessions.data || []).find((c) => c.id === sid) || null;
  const projectId = session?.project_id || (session ? null : projectParam || activeProject?.id || null); // a stored chat's project wins; a new chat starts in the project selected in the header
  const project = projectId ? (projects || []).find((p) => p.id === projectId) || { id: projectId, name: session?.project_name || 'Project' } : null;

  const session0 = (sessions.data || []).find((c) => c.id === sid) || null;
  const mode = chat.mode !== undefined ? chat.mode : session0 ? session0.agent_mode || null : pref; // null = a plain chat
  const setMode = (m) => {
    patch(sid, (c) => ({ ...c, mode: m }));
    if (m) { setPref(m); try { localStorage.setItem('ask.agentMode', m); } catch {} }
  };
  const send = (body, { editOf = null, parent, approved = [], asMode } = {}) => {
    const t = body.trim();
    if (!t || !sid || status !== 'open') return false;
    if (chat.busy && !editOf && asMode === undefined && (mode === 'auto' || mode === 'normal')) {
      // The agent is working: hand it the message. It reads it at its next step and changes course if asked.
      patch(sid, (c) => ({ ...c, steered: [...(c.steered || []), t] }));
      realtime.send({ type: 'chat.send', session_id: sid, text: t, parent_id: null, edit_of: null, project_id: null, agent_mode: mode, approved: [] });
      return true;
    }
    if (chat.busy) return false;
    const tip = parent !== undefined ? parent : path.length ? path[path.length - 1].m.id : null;
    stick.current = true;
    patch(sid, (c) => ({ ...c, busy: true, error: null, approvals: [], question: null, memoryNote: null, live: { parent: tip, user: t, a: { content: '', steps: [], startedAt: Date.now() } } }));
    realtime.send({ type: 'chat.send', session_id: sid, subject: chat.rows?.length ? null : subject, text: t, parent_id: editOf ? null : tip, edit_of: editOf,
      project_id: !chat.rows?.length && projectId ? projectId : null, agent_mode: asMode !== undefined ? asMode : mode, approved });
    return true;
  };
  // Approval cards: Approve sends what the card showed (and nothing else); Decline just says no.
  const approve = (a) => send(`Approved: ${a.title}. Go ahead.`, { approved: [{ tool: a.tool, args: a.full_args }] });
  const answer = (text) => send(text);
  // A job the agent started has finished: show it as done and hand the result back so the agent carries on.
  const jobDone = (j, job) => {
    patchJobs(j.job_id);
    if (mode && !chat.busy) send(`The job finished (${job?.status || 'done'}): ${j.what}. Read its result and carry on with the next task.`);
  };
  const patchJobs = (jid) => patch(sid, (c) => ({ ...c, jobs: (c.jobs || []).filter((x) => x.job_id !== jid) }));
  const decline = () => send('No, do not do that. Suggest something else or ask me what I want.');
  // Plan mode ends with the user's approval: switch to executing and tell the agent to start.
  const approvePlan = (m) => { setMode(m); return send('The plan is approved. Go ahead and carry it out.', { asMode: m }); };
  const editMessage = (p, t) => {
    // A new version beside the edited message: the old one and its answer stay one click away.
    patch(sid, (c) => ({ ...c, sel: { ...c.sel, [p.key]: p.n } }));
    send(t, { editOf: p.m.id, parent: p.m.parent_id || null });
  };
  const pick = (key, i) => patch(sid, (c) => ({ ...c, sel: { ...c.sel, [key]: i } }));

  const fresh = (inProject = null) => {
    const id = newId();
    patch(id, (c) => ({ ...c, rows: [] }));
    router.push(`/app/ask?c=${id}${inProject ? `&p=${inProject}` : ''}`);
  };
  const removeSession = async (c) => {
    try {
      await api(`/projects/trash/chat_session/${c.id}`, { method: 'DELETE' });
      if (c.id === sid) fresh();
      sessions.reload();
      toast('Conversation moved to Trash');
    } catch (e) { toast(e.message, { tone: 'error' }); }
  };
  const updateSession = async (c, body, message) => {
    try {
      await api(`/chat/sessions/${c.id}`, { method: 'PATCH', body });
      sessions.reload();
      if (message) toast(message);
    } catch (e) { toast(e.message, { tone: 'error' }); }
  };
  const renameSession = (c, title) => updateSession(c, { title });
  const moveSession = (c, toProject) => updateSession(c, { move: true, project_id: toProject }, toProject ? `Moved to ${(projects || []).find((p) => p.id === toProject)?.name || 'project'}` : 'Removed from the project');

  const value = {
    sid, chat, chats, shown, path, status, subject, sessions, project, projects: projects || [], stick,
    mode, setMode, approve, decline, answer, jobDone, approvePlan, patchChat: (fn) => patch(sid, fn), send, editMessage, pick, fresh, removeSession, renameSession, moveSession,
  };
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
