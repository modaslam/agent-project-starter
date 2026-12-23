import { useQuery } from '@tanstack/react-query';
import { useEffect, useRef, useState } from 'react';
import { getLiveProgress, type RunRecord } from '../api/client';

export type LiveSurface = 'conversation' | 'collaboration';

// Studio runs one live request at a time, so every view shares its progress.
export const LIVE_KEY = ['live-progress'] as const;
const POLL_MS = 350;
const SETTLE_MS = 3000;

function useLiveProgress(surface: LiveSurface, owner: string, always: boolean) {
  const matches = (active?: { surface: LiveSurface; owner: string } | null) =>
    active?.surface === surface && active.owner === owner;
  const query = useQuery({
    queryKey: LIVE_KEY,
    queryFn: ({ signal }) => getLiveProgress(signal),
    refetchInterval: ({ state }) => (always || matches(state.data?.active) ? POLL_MS : false),
    staleTime: 0,
    retry: false,
    gcTime: 0,
  });
  const active = query.data?.active;
  return { live: matches(active) ? active : undefined, checked: query.isSuccess };
}

export function useActiveProgress(surface: LiveSurface, owner: string, member?: number) {
  const { live: active } = useLiveProgress(surface, owner, true);
  return surface === 'conversation' || active?.member === member ? active : undefined;
}

/** Find a request that was started earlier and is still running, after its page was left. */
export function useResumedRun({
  surface,
  owner,
  records,
  sending,
  refresh,
}: {
  surface: LiveSurface;
  owner: string;
  records?: RunRecord[];
  sending: boolean;
  refresh: () => void;
}) {
  const { live, checked } = useLiveProgress(surface, owner, false);
  const [resumed, setResumed] = useState<{ runId: string; member?: number | null }>();
  // A saved run has a "finished" event only once its result is recorded.
  const settled = (runId: string) =>
    records?.some(
      ({ run }) => run.run_id === runId && run.events.some((event) => event.stage === 'finished'),
    );
  if (records && live && !sending && resumed?.runId !== live.run_id && !settled(live.run_id))
    setResumed({ runId: live.run_id, member: live.member });
  const current = resumed && !settled(resumed.runId) ? resumed : undefined;
  const waiting = !!current;
  const latest = useRef(refresh);
  useEffect(() => {
    latest.current = refresh;
  });
  useEffect(() => {
    if (!waiting) return;
    latest.current();
    const timer = setInterval(() => latest.current(), 1000);
    return () => clearInterval(timer);
  }, [waiting]);
  // A reply can finish between loading its record and checking progress, so load it once more.
  const running = !!live;
  const unfinished = records?.find(({ run }) => !settled(run.run_id))?.run.run_id;
  useEffect(() => {
    if (unfinished && checked && !running) latest.current();
  }, [unfinished, checked, running]);
  // If the result never arrives, for example after a restart, show the saved record instead.
  useEffect(() => {
    if (!waiting || running) return;
    const timer = setTimeout(() => setResumed(undefined), SETTLE_MS);
    return () => clearTimeout(timer);
  }, [waiting, running]);
  return current;
}
