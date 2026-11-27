import { useQuery } from '@tanstack/react-query';
import { getReadiness, getWorkspace } from './client';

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
