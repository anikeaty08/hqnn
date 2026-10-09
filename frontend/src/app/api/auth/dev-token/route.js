import { createHmac } from 'node:crypto';
import { NextResponse } from 'next/server';

export const dynamic = 'force-dynamic';

const b64url = (input) => Buffer.from(input).toString('base64url');

/**
 * Local development sign-in: mints the HS256 token the backend accepts when AUTH_MODE=dev.
 * The secret never reaches the browser. Disabled unless AUTH_MODE is "dev" and either NODE_ENV is not production or ALLOW_DEV_AUTH=true.
 */
export async function POST(request) {
  const mode = process.env.AUTH_MODE || 'dev';
  const secret = process.env.DEV_JWT_SECRET;
  const allowed = process.env.NODE_ENV !== 'production' || process.env.ALLOW_DEV_AUTH === 'true';
  if (mode !== 'dev' || !allowed || !secret) {
    return NextResponse.json({ error: { code: 'unavailable', message: 'Development sign-in is not enabled on this deployment.' } }, { status: 404 });
  }
  let body;
  try {
    body = await request.json();
  } catch {
    body = {};
  }
  const email = String(body.email || '').trim().toLowerCase();
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email) || email.length > 254) {
    return NextResponse.json({ error: { code: 'invalid', message: 'Enter a valid work email.' } }, { status: 422 });
  }
  const name = String(body.name || '').trim().slice(0, 120) || undefined;
  const ttl = body.remember ? 60 * 60 * 12 : 60 * 60 * 2;
  const exp = Math.floor(Date.now() / 1000) + ttl;
  const header = b64url(JSON.stringify({ alg: 'HS256', typ: 'JWT' }));
  const payload = b64url(JSON.stringify({ sub: `dev:${email}`, email, name, exp }));
  const sig = createHmac('sha256', secret).update(`${header}.${payload}`).digest('base64url');
  return NextResponse.json({ token: `${header}.${payload}.${sig}`, exp, email });
}
