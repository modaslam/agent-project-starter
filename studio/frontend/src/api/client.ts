import createClient from 'openapi-fetch';
import type { components, paths } from './generated';

export type Agent = components['schemas']['AgentSummary'];
export type Workspace = components['schemas']['Workspace'];
export type Readiness = components['schemas']['Readiness'];
export type AgentCreate = components['schemas']['AgentCreate'];
export type AgentEditor = components['schemas']['AgentEditor'];
export type LifecyclePreview = components['schemas']['LifecyclePreview'];
export type LifecycleChange = components['schemas']['LifecycleChange'];
export type EditableSettings = components['schemas']['EditableSettings'];
export type ProviderStatus = components['schemas']['ProviderStatus'];
export type Providers = components['schemas']['Providers'];
export type ModelCatalog = components['schemas']['ModelCatalog'];
export type ModelProvider = ModelCatalog['provider'];
export type PlaygroundPlan = components['schemas']['PlaygroundPlan'];
export type EvaluationJudgePlan = components['schemas']['EvaluationJudgePlan'];
export type PlaygroundRun = components['schemas']['PlaygroundRun'];
export type PlaygroundState = components['schemas']['PlaygroundState'];
export type PlaygroundStart = components['schemas']['PlaygroundStart'];
export type RunHistory = components['schemas']['RunHistory'];
export type RunRecord = components['schemas']['RunRecord'];
export type ConversationThread = components['schemas']['ConversationThread'];
export type ConversationCreate = components['schemas']['ConversationCreate'];
export type ConversationChange = components['schemas']['ConversationChange'];
export type ConversationSend = components['schemas']['ConversationSend'];
export type CollaborationAssignment = components['schemas']['CollaborationAssignment'];
export type CollaborationCreate = components['schemas']['CollaborationCreate'];
export type CollaborationDetail = components['schemas']['CollaborationDetail'];
export type CollaborationRun = components['schemas']['CollaborationRun'];
export type CollaborationDelete = components['schemas']['CollaborationDelete'];
export type OrganizationIndex = components['schemas']['OrganizationIndex'];
export type OrganizationRole = components['schemas']['OrganizationRole'];
export type OrganizationTeam = components['schemas']['OrganizationTeam'];
export type OrganizationRoleEdit = components['schemas']['OrganizationRoleEdit'];
export type OrganizationTeamEdit = components['schemas']['OrganizationTeamEdit'];
export type OrganizationDelete = components['schemas']['OrganizationDelete'];
export type WorkflowEdge = components['schemas']['WorkflowEdge'];
export type WorkflowPosition = components['schemas']['WorkflowPosition'];
export type LiveProgress = components['schemas']['LiveProgress'];
export type RunSummary = components['schemas']['RunSummary'];
export type ArchiveBundle = components['schemas']['ArchiveBundle'];
export type HistorySettings = components['schemas']['HistorySettings'];
export type EvaluationCase = components['schemas']['EvaluationCase'];
export type EvaluationSuite = components['schemas']['EvaluationSuite'];
export type EvaluationCreate = components['schemas']['EvaluationCreate'];
export type EvaluationReview = components['schemas']['EvaluationReview'];
export type EvaluationScore = components['schemas']['EvaluationScore'];
export type EvaluationHistory = components['schemas']['EvaluationHistory'];
export type KnowledgeCollection = components['schemas']['KnowledgeCollection'];
export type KnowledgeDocument = components['schemas']['KnowledgeDocument'];
export type KnowledgeEdit = components['schemas']['KnowledgeEdit'];
export type KnowledgeHit = components['schemas']['KnowledgeHit'];
export type KnowledgeIndex = components['schemas']['KnowledgeIndex'];
export type KnowledgeIndexPreview = components['schemas']['KnowledgeIndexPreview'];
export type KnowledgePdfPreview = components['schemas']['KnowledgePdfPreview'];
export type ChunkingSettings = components['schemas']['ChunkingSettings'];
export type RetrievalHit = components['schemas']['RetrievalHit'];
export type RetrievalMode = components['schemas']['KnowledgeRetrieval']['mode'];
export type RetrievalPreferences = components['schemas']['RetrievalPreferences'];
export type RetrievalSettings = components['schemas']['RetrievalSettings'];

const api = createClient<paths>({ baseUrl: '' });

export type CreationOptions = components['schemas']['CreationOptions'];
export type SkillEntry = components['schemas']['SkillEntry'];
export type WebPagePreview = components['schemas']['WebPagePreview'];

export async function getSkills(signal?: AbortSignal) {
  const result = await api.GET('/api/v1/skills', { headers: await sessionHeaders(), signal });
  if (!result.data) throw apiError(result.error, 'Could not load the skill library.');
  return result.data;
}

export async function getSkill(name: string, signal?: AbortSignal) {
  const result = await api.GET('/api/v1/skills/{name}', {
    params: { path: { name } },
    headers: await sessionHeaders(),
    signal,
  });
  if (!result.data) throw apiError(result.error, 'Could not open the skill.');
  return result.data;
}

export async function saveSkill(body: components['schemas']['SkillEdit']) {
  const result = await api.POST('/api/v1/skills', { body, headers: await sessionHeaders() });
  if (!result.data) throw apiError(result.error, 'Could not save the skill.');
  return result.data;
}

export async function previewSkillImport(url: string) {
  const result = await api.POST('/api/v1/skills/import-preview', {
    body: { url },
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not read the skill source.');
  return result.data;
}

export async function previewWebPage(url: string) {
  const result = await api.POST('/api/v1/web/preview', {
    body: { url },
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not read the webpage.');
  return result.data;
}

export async function saveAgentTools(
  name: string,
  body: components['schemas']['ToolSelectionEdit'],
) {
  const result = await api.PUT('/api/v1/agents/{name}/tools', {
    params: { path: { name } },
    headers: await sessionHeaders(),
    body,
  });
  if (!result.data) throw apiError(result.error, 'Could not save the tool selection.');
  return result.data;
}

export type WorkspaceBundle = components['schemas']['WorkspaceBundle'];
export type BundleSelection = components['schemas']['BundleSelection'];
export type BundleReview = components['schemas']['BundleReview'];
export type BundlePreview = components['schemas']['BundlePreview'];
export type BundleResolution = components['schemas']['BundleResolution'];

export async function exportWorkspaceBundle(body: BundleSelection) {
  const result = await api.POST('/api/v1/bundles/export', {
    body,
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not export the selected assets.');
  return result.data;
}

export async function previewWorkspaceBundle(body: BundleReview) {
  const result = await api.POST('/api/v1/bundles/preview', {
    body,
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'This workspace bundle could not be validated.');
  return result.data;
}

export async function importWorkspaceBundle(body: BundleReview & { revision: string }) {
  const result = await api.POST('/api/v1/bundles/import', {
    body,
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not import the workspace bundle.');
  return result.data;
}

export async function getPendingWorkspaceBundle(signal?: AbortSignal) {
  const result = await api.GET('/api/v1/bundles/pending', {
    signal,
    headers: await sessionHeaders(signal),
  });
  if (!result.response.ok) throw apiError(result.error, 'Could not check for a pending import.');
  return result.data ?? null;
}

export async function resumeWorkspaceBundle(revision: string) {
  const result = await api.POST('/api/v1/bundles/resume', {
    body: { revision },
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not finish the pending import.');
  return result.data;
}

export async function discardWorkspaceBundle(revision: string) {
  const result = await api.POST('/api/v1/bundles/discard', {
    body: { revision },
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not discard the pending import.');
  return result.data;
}

export type AnalyticsRun = components['schemas']['AnalyticsRun'];
export type AnalyticsPrice = components['schemas']['AnalyticsPrice'];
export type AnalyticsPricing = components['schemas']['AnalyticsPricing'];

export async function getAnalytics(signal?: AbortSignal) {
  const result = await api.GET('/api/v1/analytics', {
    headers: await sessionHeaders(signal),
    signal,
  });
  if (!result.data) throw apiError(result.error, 'Could not load local analytics.');
  return result.data;
}

export async function saveAnalyticsPricing(body: AnalyticsPricing) {
  const result = await api.PUT('/api/v1/analytics/pricing', {
    body,
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not save model prices.');
  return result.data;
}

export async function getSpending(signal?: AbortSignal) {
  const result = await api.GET('/api/v1/spending', {
    headers: await sessionHeaders(signal),
    signal,
  });
  if (!result.data) throw apiError(result.error, 'Could not load spending.');
  return result.data;
}

export async function saveSpendingLimit(body: components['schemas']['SpendingLimit']) {
  const result = await api.PUT('/api/v1/spending/limit', {
    body,
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not save the monthly limit.');
  return result.data;
}

export async function planEvaluationJudge(
  body: components['schemas']['EvaluationJudgePlanRequest'],
) {
  const result = await api.POST('/api/v1/evaluations/judge/plan', {
    body,
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not price this assessment.');
  return result.data;
}

export async function discoverLocalModels() {
  const result = await api.GET('/api/v1/playground/local-models', {
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not discover local models.');
  return result.data;
}

export async function checkLocalModel(model: string) {
  const result = await api.GET('/api/v1/playground/local-models/readiness', {
    params: { query: { model } },
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not check the selected model.');
  return result.data;
}

export async function runLocalModel(body: components['schemas']['LocalModelRun']) {
  const result = await api.POST('/api/v1/playground/local-models/run', {
    body,
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not run the local model test.');
  return result.data;
}

export async function getLiveProgress(signal?: AbortSignal) {
  const result = await api.GET('/api/v1/live', { headers: await sessionHeaders(signal), signal });
  if (!result.data) throw apiError(result.error, 'Could not read live execution progress.');
  return result.data;
}

export async function cancelLiveProgress(run_id: string) {
  const result = await api.POST('/api/v1/live/cancel', {
    body: { run_id },
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not cancel the live request.');
  return result.data;
}

export async function getCollaborations(signal?: AbortSignal) {
  const result = await api.GET('/api/v1/collaborations', {
    headers: await sessionHeaders(signal),
    signal,
  });
  if (!result.data) throw apiError(result.error, 'Could not load collaborations.');
  return result.data;
}

export async function getOrganizations(signal?: AbortSignal) {
  const result = await api.GET('/api/v1/organizations', {
    headers: await sessionHeaders(signal),
    signal,
  });
  if (!result.data) throw apiError(result.error, 'Could not load organizations.');
  return result.data;
}

export async function saveOrganizationRole(body: OrganizationRoleEdit) {
  const result = await api.POST('/api/v1/organizations/roles', {
    body,
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not save role.');
  return result.data;
}

export async function saveOrganizationTeam(body: OrganizationTeamEdit) {
  const result = await api.POST('/api/v1/organizations/teams', {
    body,
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not save team.');
  return result.data;
}

export async function deleteOrganizationEntry(body: OrganizationDelete) {
  const result = await api.POST('/api/v1/organizations/delete', {
    body,
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not delete catalog entry.');
  return result.data;
}

export async function getCollaboration(ident: string, signal?: AbortSignal) {
  const result = await api.GET('/api/v1/collaborations/{ident}', {
    params: { path: { ident } },
    headers: await sessionHeaders(signal),
    signal,
  });
  if (!result.data) throw apiError(result.error, 'Could not load collaboration.');
  return result.data;
}

export async function createCollaboration(body: CollaborationCreate) {
  const result = await api.POST('/api/v1/collaborations', {
    body,
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not create collaboration.');
  return result.data;
}

export async function contributeCollaboration(ident: string, body: CollaborationRun) {
  const result = await api.POST('/api/v1/collaborations/{ident}/contribute', {
    params: { path: { ident } },
    body,
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Contribution failed. Refresh before retrying.');
  return result.data;
}

export async function deleteCollaboration(ident: string, body: CollaborationDelete) {
  const result = await api.POST('/api/v1/collaborations/{ident}/delete', {
    params: { path: { ident } },
    body,
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not delete collaboration.');
  return result.data;
}

export async function getConversations(signal?: AbortSignal) {
  const result = await api.GET('/api/v1/conversations', {
    headers: await sessionHeaders(signal),
    signal,
  });
  if (!result.data) throw apiError(result.error, 'Could not load conversations.');
  return result.data;
}

export async function getConversation(ident: string, signal?: AbortSignal) {
  const result = await api.GET('/api/v1/conversations/{ident}', {
    params: { path: { ident } },
    headers: await sessionHeaders(signal),
    signal,
  });
  if (!result.data) throw apiError(result.error, 'Could not load conversation.');
  return result.data;
}

export async function createConversation(body: ConversationCreate) {
  const result = await api.POST('/api/v1/conversations', { body, headers: await sessionHeaders() });
  if (!result.data) throw apiError(result.error, 'Could not create conversation.');
  return result.data;
}

export async function changeConversation(ident: string, body: ConversationChange) {
  const result = await api.POST('/api/v1/conversations/{ident}/change', {
    params: { path: { ident } },
    body,
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not change conversation.');
  return result.data.thread;
}

export async function sendConversationMessage(ident: string, body: ConversationSend) {
  const result = await api.POST('/api/v1/conversations/{ident}/send', {
    params: { path: { ident } },
    body,
    headers: await sessionHeaders(),
  });
  if (!result.data)
    throw apiError(result.error, 'Could not send message. Refresh before retrying.');
  return result.data;
}

function apiError(error: unknown, fallback: string): Error {
  if (
    typeof error === 'object' &&
    error !== null &&
    'detail' in error &&
    typeof error.detail === 'string'
  )
    return new Error(error.detail);
  return new Error(fallback);
}

async function sessionHeaders(signal?: AbortSignal): Promise<Record<string, string>> {
  const result = await api.GET('/api/v1/session', { signal });
  if (!result.data)
    throw new Error('Could not establish the local Studio session. Reload this page.');
  return { 'X-Studio-Token': result.data.token };
}

export async function getRunHistory(signal?: AbortSignal): Promise<RunHistory> {
  const result = await api.GET('/api/v1/playground/history', {
    headers: await sessionHeaders(signal),
    signal,
  });
  if (!result.data) throw apiError(result.error, 'Could not load run history.');
  return result.data;
}

export async function getRunRecord(run_id: string, signal?: AbortSignal): Promise<RunRecord> {
  const result = await api.GET('/api/v1/playground/history/{run_id}', {
    params: { path: { run_id } },
    headers: await sessionHeaders(signal),
    signal,
  });
  if (!result.data) throw apiError(result.error, 'Could not load stored run.');
  return result.data;
}

export async function deleteRunRecord(run_id: string): Promise<RunHistory> {
  const result = await api.POST('/api/v1/playground/history/delete', {
    body: { run_id },
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not delete stored run.');
  return result.data;
}

export async function archiveRuns(run_ids: string[]): Promise<RunHistory> {
  const result = await api.POST('/api/v1/playground/history/archive', {
    body: { run_ids },
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not archive runs.');
  return result.data;
}

export async function updateHistorySettings(body: HistorySettings): Promise<RunHistory> {
  const result = await api.PUT('/api/v1/playground/history/settings', {
    body,
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not update history settings.');
  return result.data;
}

export async function exportArchive(run_ids: string[]): Promise<ArchiveBundle> {
  const result = await api.POST('/api/v1/playground/history/export', {
    body: { run_ids },
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not export archive.');
  return result.data;
}

export async function importArchive(body: ArchiveBundle): Promise<RunHistory> {
  const result = await api.POST('/api/v1/playground/history/import', {
    body,
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not import archive.');
  return result.data;
}

export async function getEvaluationCases(signal?: AbortSignal): Promise<EvaluationSuite> {
  const result = await api.GET('/api/v1/evaluations/cases', {
    headers: await sessionHeaders(signal),
    signal,
  });
  if (!result.data) throw apiError(result.error, 'Could not load evaluation cases.');
  return result.data;
}

export async function getEvaluationReviews(signal?: AbortSignal): Promise<EvaluationHistory> {
  const result = await api.GET('/api/v1/evaluations/reviews', {
    headers: await sessionHeaders(signal),
    signal,
  });
  if (!result.data) throw apiError(result.error, 'Could not load evaluation reviews.');
  return result.data;
}

export async function getEvaluationReview(
  review_id: string,
  signal?: AbortSignal,
): Promise<EvaluationReview> {
  const result = await api.GET('/api/v1/evaluations/reviews/{review_id}', {
    params: { path: { review_id } },
    headers: await sessionHeaders(signal),
    signal,
  });
  if (!result.data) throw apiError(result.error, 'Could not load evaluation review.');
  return result.data;
}

export async function createEvaluationReview(body: EvaluationCreate): Promise<EvaluationReview> {
  const result = await api.POST('/api/v1/evaluations/reviews', {
    body,
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not save evaluation review.');
  return result.data;
}

export async function judgeEvaluation(
  body: components['schemas']['EvaluationJudgeRequest'],
): Promise<EvaluationReview> {
  const result = await api.POST('/api/v1/evaluations/judge', {
    body,
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Automated assessment failed.');
  return result.data;
}

export async function getKnowledge(
  name: string,
  signal?: AbortSignal,
): Promise<KnowledgeCollection> {
  const result = await api.GET('/api/v1/agents/{name}/knowledge', {
    params: { path: { name } },
    headers: await sessionHeaders(signal),
    signal,
  });
  if (!result.data) throw apiError(result.error, 'Could not load knowledge.');
  return result.data;
}

export async function saveKnowledge(
  name: string,
  body: KnowledgeEdit,
): Promise<KnowledgeCollection> {
  const result = await api.PUT('/api/v1/agents/{name}/knowledge', {
    params: { path: { name } },
    body,
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not save knowledge.');
  return result.data;
}

export async function removeKnowledge(
  name: string,
  id: string,
  revision: string,
): Promise<KnowledgeCollection> {
  const result = await api.POST('/api/v1/agents/{name}/knowledge/remove', {
    params: { path: { name } },
    body: { id, revision },
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not remove knowledge.');
  return result.data;
}

export async function searchKnowledge(
  name: string,
  query: string,
  collectionName?: string,
  limit?: number,
): Promise<KnowledgeHit[]> {
  const result = await api.POST('/api/v1/agents/{name}/knowledge/search', {
    params: { path: { name } },
    body: { query, collection_name: collectionName, limit },
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not search knowledge.');
  return result.data.hits;
}

export async function getKnowledgeIndex(
  name: string,
  signal?: AbortSignal,
): Promise<KnowledgeIndex> {
  const result = await api.GET('/api/v1/agents/{name}/knowledge/index', {
    params: { path: { name } },
    headers: await sessionHeaders(signal),
    signal,
  });
  if (!result.data) throw apiError(result.error, 'Could not load vector index.');
  return result.data;
}

export async function previewKnowledgePdf(content: string): Promise<KnowledgePdfPreview> {
  const result = await api.POST('/api/v1/knowledge/pdf-preview', {
    body: { content },
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not read the PDF.');
  return result.data;
}

export async function previewKnowledgeIndex(
  name: string,
  chunking: ChunkingSettings,
): Promise<KnowledgeIndexPreview> {
  const result = await api.GET('/api/v1/agents/{name}/knowledge/index/preview', {
    params: { path: { name }, query: chunking },
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not preview knowledge chunks.');
  return result.data;
}

export async function saveRetrievalPreferences(name: string, body: RetrievalPreferences) {
  const result = await api.PUT('/api/v1/agents/{name}/knowledge/retrieval-settings', {
    params: { path: { name } },
    body,
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not save retrieval settings.');
  return result.data;
}

export async function changeKnowledgeIndex(
  name: string,
  revision: string,
  action: 'rebuild' | 'clear',
  approval?: Pick<KnowledgeIndexPreview, 'chunking' | 'preview_token'>,
): Promise<KnowledgeIndex> {
  const result = await api.POST('/api/v1/agents/{name}/knowledge/index', {
    params: { path: { name } },
    body: { revision, action, ...approval },
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not change vector index.');
  return result.data;
}

export async function retrieveKnowledge(
  name: string,
  query: string,
  mode: RetrievalMode,
  collectionName?: string,
  overrides?: { limit?: number; semantic_weight?: number },
): Promise<RetrievalHit[]> {
  const result = await api.POST('/api/v1/agents/{name}/knowledge/retrieve', {
    params: { path: { name } },
    body: { query, mode, collection_name: collectionName, ...overrides },
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not retrieve knowledge.');
  return result.data.hits;
}

export async function getPlaygroundPlan(
  name: string,
  signal?: AbortSignal,
): Promise<PlaygroundPlan> {
  const result = await api.GET('/api/v1/agents/{name}/playground', {
    params: { path: { name } },
    headers: await sessionHeaders(signal),
    signal,
  });
  if (!result.data) throw apiError(result.error, 'Could not load the run plan.');
  return result.data;
}

export async function getPlaygroundRun(signal?: AbortSignal): Promise<PlaygroundState> {
  const result = await api.GET('/api/v1/playground/run', {
    headers: await sessionHeaders(signal),
    signal,
  });
  if (!result.data) throw apiError(result.error, 'Could not load the run status.');
  return result.data;
}

export async function startPlaygroundRun(body: PlaygroundStart): Promise<PlaygroundRun> {
  const result = await api.POST('/api/v1/playground/run', {
    body,
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not start the run.');
  return result.data;
}

export async function cancelPlaygroundRun(run_id: string): Promise<PlaygroundState> {
  const result = await api.POST('/api/v1/playground/cancel', {
    body: { run_id },
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not cancel the run.');
  return result.data;
}

export async function getProviders(signal?: AbortSignal): Promise<Providers> {
  const result = await api.GET('/api/v1/providers', {
    headers: await sessionHeaders(signal),
    signal,
  });
  if (!result.data) throw apiError(result.error, 'Could not load providers.');
  return result.data;
}

export async function getModelCatalog(
  provider: ModelProvider,
  signal?: AbortSignal,
): Promise<ModelCatalog> {
  const result = await api.GET('/api/v1/providers/{provider}/models', {
    params: { path: { provider } },
    headers: await sessionHeaders(signal),
    signal,
  });
  if (!result.data) throw apiError(result.error, 'Could not load model catalog.');
  return result.data;
}

export async function discoverModels(provider: ModelProvider): Promise<ModelCatalog> {
  const result = await api.POST('/api/v1/providers/{provider}/models', {
    params: { path: { provider } },
    body: { discover: true },
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not discover models.');
  return result.data;
}

export async function saveCredential(
  provider: 'openai' | 'claude',
  revision: string,
  credential: string | null,
  useEnvironment = false,
): Promise<Providers> {
  const result = await api.PUT('/api/v1/providers/{provider}', {
    params: { path: { provider } },
    body: { revision, credential, use_environment: useEnvironment },
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not save credential.');
  return result.data;
}

export async function getCreationOptions(signal?: AbortSignal) {
  const result = await api.GET('/api/v1/agents/options', { signal });
  if (!result.data) throw new Error('Could not load registered toolsets.');
  return result.data;
}

export async function createAgent(body: AgentCreate) {
  const result = await api.POST('/api/v1/agents', { body, headers: await sessionHeaders() });
  if (!result.data) throw apiError(result.error, 'Could not create the agent.');
  return result.data;
}

export async function getAgentEditor(name: string, signal?: AbortSignal): Promise<AgentEditor> {
  const result = await api.GET('/api/v1/agents/{name}/editor', {
    params: { path: { name } },
    headers: await sessionHeaders(signal),
    signal,
  });
  if (!result.data) throw apiError(result.error, 'Could not load agent settings.');
  return result.data;
}

export async function getAgentVersions(name: string, signal?: AbortSignal) {
  const result = await api.GET('/api/v1/agents/{name}/versions', {
    params: { path: { name } },
    headers: await sessionHeaders(signal),
    signal,
  });
  if (!result.data) throw apiError(result.error, 'Could not load agent versions.');
  return result.data;
}

export async function compareAgentVersions(
  name: string,
  version_id: string,
  against?: string,
  signal?: AbortSignal,
) {
  const result = await api.GET('/api/v1/agents/{name}/versions/{version_id}', {
    params: { path: { name, version_id }, query: { against } },
    headers: await sessionHeaders(signal),
    signal,
  });
  if (!result.data) throw apiError(result.error, 'Could not compare agent versions.');
  return result.data;
}

export async function restoreAgentVersion(name: string, version: string, revision: string) {
  const result = await api.POST('/api/v1/agents/{name}/versions/restore', {
    params: { path: { name } },
    headers: await sessionHeaders(),
    body: { version, revision },
  });
  if (!result.data) throw apiError(result.error, 'Could not restore the selected version.');
  return result.data;
}

export async function getAgentLifecycle(
  name: string,
  signal?: AbortSignal,
): Promise<LifecyclePreview> {
  const result = await api.GET('/api/v1/agents/{name}/lifecycle', {
    params: { path: { name } },
    headers: await sessionHeaders(signal),
    signal,
  });
  if (!result.data) throw apiError(result.error, 'Could not inspect agent lifecycle.');
  return result.data;
}

export async function changeAgentLifecycle(name: string, body: LifecycleChange) {
  const result = await api.POST('/api/v1/agents/{name}/lifecycle', {
    params: { path: { name } },
    body,
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not change agent lifecycle.');
  return result.data;
}

export async function saveAgentConfig(
  name: string,
  revision: string,
  settings: EditableSettings,
): Promise<AgentEditor> {
  const result = await api.PUT('/api/v1/agents/{name}/config', {
    params: { path: { name } },
    body: { revision, settings },
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not save configuration.');
  return result.data;
}

export async function saveAgentInstructions(
  name: string,
  revision: string,
  instructions: string,
): Promise<AgentEditor> {
  const result = await api.PUT('/api/v1/agents/{name}/instructions', {
    params: { path: { name } },
    body: { revision, instructions },
    headers: await sessionHeaders(),
  });
  if (!result.data) throw apiError(result.error, 'Could not save instructions.');
  return result.data;
}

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
