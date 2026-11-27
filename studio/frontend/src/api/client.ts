import createClient from 'openapi-fetch';
import type { components, paths } from './generated';

export type Agent = components['schemas']['AgentSummary'];
export type Workspace = components['schemas']['Workspace'];
export type Readiness = components['schemas']['Readiness'];

const api = createClient<paths>({ baseUrl: '' });

export async function getWorkspace(signal?: AbortSignal): Promise<Workspace> {
  const result = await api.GET('/api/v1/workspace', { signal });
  if (!result.data) throw new Error('Could not load the workspace. Check that Studio is running.');
  return result.data;
}

export async function getReadiness(
  name: string,
  includeDev: boolean,
  signal?: AbortSignal,
): Promise<Readiness> {
  const result = await api.GET('/api/v1/agents/{name}/readiness', {
    params: { path: { name }, query: { include_dev: includeDev } },
    signal,
  });
  if (!result.data) throw new Error('Could not complete readiness checks. Try again.');
  return result.data;
}
