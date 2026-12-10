'use client';

import { useEffect, useState } from 'react';

/** First name for greetings; falls back to the part of the email before "@". */
export function firstName(me) {
  const name = me?.name?.trim();
  if (name) return name.split(/\s+/)[0];
  const local = me?.email?.split('@')[0];
  return local ? local.charAt(0).toUpperCase() + local.slice(1) : '';
}

export function displayName(me) {
  return me?.name?.trim() || me?.email || (me?.auth === 'api_key' ? 'API key session' : '');
}

export function initials(me) {
  const name = me?.name?.trim();
  if (name) {
    const parts = name.split(/\s+/);
    return ((parts[0]?.[0] || '') + (parts.length > 1 ? parts[parts.length - 1][0] : '')).toUpperCase();
  }
  return (me?.email?.[0] || '?').toUpperCase();
}

/** Time-of-day greeting for the viewer's own clock (their device's time zone, not the server's). */
export function greetingFor(date) {
  const h = date.getHours();
  if (h >= 5 && h < 12) return 'Good morning';
  if (h >= 12 && h < 17) return 'Good afternoon';
  if (h >= 17 && h < 22) return 'Good evening';
  return 'Working late';
}

/**
 * The viewer's local time, re-read every minute. Null until mounted: the page is pre-rendered on the
 * server, whose clock and time zone are not the viewer's, so nothing time-dependent renders there.
 */
export function useLocalClock() {
  const [now, setNow] = useState(null);
  useEffect(() => {
    setNow(new Date());
    let timer;
    const tick = () => {
      setNow(new Date());
      timer = setTimeout(tick, 60_000 - (Date.now() % 60_000));
    };
    timer = setTimeout(tick, 60_000 - (Date.now() % 60_000));
    return () => clearTimeout(timer);
  }, []);
  return now;
}

/** "Chrome on Windows" from a user-agent string; good enough to recognise your own devices. */
export function describeAgent(ua) {
  if (!ua) return 'Unknown device';
  const browser = /Edg\//.test(ua) ? 'Edge' : /OPR\//.test(ua) ? 'Opera' : /Firefox\//.test(ua) ? 'Firefox'
    : /Chrome\//.test(ua) ? 'Chrome' : /Safari\//.test(ua) ? 'Safari' : /curl|python|httpx|node/i.test(ua) ? 'Script' : 'Browser';
  const os = /Windows/.test(ua) ? 'Windows' : /iPhone|iPad/.test(ua) ? 'iOS' : /Mac OS X/.test(ua) ? 'macOS'
    : /Android/.test(ua) ? 'Android' : /Linux/.test(ua) ? 'Linux' : '';
  return os ? `${browser} on ${os}` : browser;
}
