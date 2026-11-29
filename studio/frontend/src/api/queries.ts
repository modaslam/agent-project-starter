import { useQuery } from '@tanstack/react-query';
import {
  getOrganizations,
  getPlaygroundRun,
  getReadiness,
  getWorkspace,
  type PlaygroundRun,
} from './client';

export const organizationsKey = ['organizations'] as const;

export function useOrganizations() {
  return useQuery({
    queryKey: organizationsKey,
    queryFn: ({ signal }) => getOrganizations(signal),
  });
}

export function useWorkspace() {
  return useQuery({ queryKey: ['workspace'], queryFn: ({ signal }) => getWorkspace(signal) });
}

export function useReadiness(name: string, includeDev: boolean) {
  return useQuery({
    queryKey: ['readiness', name, includeDev],
    queryFn: ({ signal }) => getReadiness(name, includeDev, signal),
    enabled: name.length > 0,
  });
}

export function isActive(run: PlaygroundRun | null | undefined) {
  return run?.status === 'RUNNING' || run?.status === 'CANCELLING';
}

export function usePlaygroundRun(enabled = true) {
  return useQuery({
    queryKey: ['playground-run'],
    queryFn: ({ signal }) => getPlaygroundRun(signal),
    enabled,
    refetchInterval: ({ state }) => (isActive(state.data?.run) ? 350 : false),
    staleTime: 0,
  });
}
