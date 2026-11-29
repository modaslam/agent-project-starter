import { useSyncExternalStore } from 'react';
import type { Agent } from './client';

const key = 'agent-studio:show-built-in-examples';
let show = true;

function current() {
  try {
    return localStorage.getItem(key) !== 'false';
  } catch {
    return show;
  }
}

function subscribe(listener: () => void) {
  window.addEventListener(key, listener);
  window.addEventListener('storage', listener);
  return () => {
    window.removeEventListener(key, listener);
    window.removeEventListener('storage', listener);
  };
}

export function setShowBuiltInAgents(value: boolean) {
  show = value;
  try {
    localStorage.setItem(key, String(value));
  } catch {
    // The current browser session can still use the preference.
  }
  window.dispatchEvent(new Event(key));
}

export function useShowBuiltInAgents() {
  return useSyncExternalStore(subscribe, current);
}

export function useVisibleAgents(agents: Agent[] | undefined, referenced: string[] = []) {
  const showBuiltIns = useShowBuiltInAgents();
  return (agents ?? []).filter(
    (agent) => showBuiltIns || agent.source !== 'builtin' || referenced.includes(agent.name),
  );
}
