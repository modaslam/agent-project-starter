import { useQuery } from '@tanstack/react-query';
import { RefreshCw } from 'lucide-react';
import { useState } from 'react';
import { getAnalytics } from '../api/client';
import { Field } from '../components/forms';
import { ErrorPanel, Loading } from '../components/ui';
import {
  duration,
  groupBy,
  modelKey,
  modelLabel,
  money,
  number,
  providerLabels,
  sourceLabels,
  summarize,
} from '../features/analytics/metrics';
import { Pricing } from '../features/analytics/Pricing';
import { effectivePrices } from '../features/analytics/prices';
import { SpendingLimit } from '../features/analytics/SpendingLimit';
import './Analytics.css';

const dayMs = 86_400_000;
const statuses = { COMPLETED: 'Completed', FAILED: 'Failed', CANCELLED: 'Cancelled' };
const trendMetrics = { count: 'Runs', cost: 'Estimated cost', median: 'Median duration' };
type TrendMetric = keyof typeof trendMetrics;
type Snapshot = Awaited<ReturnType<typeof getAnalytics>>;

function AnalyticsReport({ data }: { data: Snapshot }) {
  const [days, setDays] = useState('30');
  const [source, setSource] = useState('');
  const [model, setModel] = useState('');
  const [agent, setAgent] = useState('');
  const [status, setStatus] = useState('');
  const [sort, setSort] = useState('count');
  const [trend, setTrend] = useState<TrendMetric>('count');
  const cutoff = Math.floor(Date.now() / dayMs) * dayMs + (1 - Number(days)) * dayMs;
  const prices = effectivePrices(data.pricing.prices);
  const modelOptions = [...groupBy(data.runs, modelKey).values()].flatMap(([run]) =>
    run ? [run] : [],
  );
  modelOptions.sort((a, b) => modelLabel(a).localeCompare(modelLabel(b)));
  const agents = Array.from(
    new Set(data.runs.flatMap((run) => (run.agent ? [run.agent] : []))),
  ).sort();
  const runs = data.runs.filter(
    (run) =>
      (!days || Date.parse(run.saved_at) >= cutoff) &&
      (!source || run.source === source) &&
      (!model || modelKey(run) === model) &&
      (!agent || run.agent === agent) &&
      (!status || run.status === status),
  );
  const total = summarize(runs, prices);
  const models = Array.from(groupBy(runs, modelKey).values()).flatMap((items) => {
    const first = items[0];
    return first ? [{ stats: summarize(items, prices), model: first }] : [];
  });
  models.sort((a, b) => {
    const metric = sort === 'cost' || sort === 'p95' ? sort : 'count';
    return (
      (b.stats[metric] ?? -1) - (a.stats[metric] ?? -1) ||
      modelLabel(a.model).localeCompare(modelLabel(b.model))
    );
  });
  const byDay = [...groupBy(runs, (run) => run.saved_at.slice(0, 10)).entries()]
    .sort(([a], [b]) => a.localeCompare(b))
    .slice(-14)
    .map(([day, items]) => ({ day, value: summarize(items, prices)[trend] }));
  const chartMax = Math.max(0, ...byDay.map(({ value }) => value ?? 0)) || 1;
  return (
    <>
      <section className="card analytics-panel" aria-label="Analytics filters">
        <div className="analytics-filter-grid">
          <Field label="Period">
            <select value={days} onChange={(event) => setDays(event.target.value)}>
              <option value="7">Last 7 days</option>
              <option value="30">Last 30 days</option>
              <option value="90">Last 90 days</option>
              <option value="">All retained runs</option>
            </select>
          </Field>
          <Field label="Source">
            <select value={source} onChange={(event) => setSource(event.target.value)}>
              <option value="">All sources</option>
              {Object.entries(sourceLabels).map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Model">
            <select value={model} onChange={(event) => setModel(event.target.value)}>
              <option value="">All models</option>
              {modelOptions.map((run) => (
                <option key={modelKey(run)} value={modelKey(run)}>
                  {providerLabels[run.provider]} · {modelLabel(run)}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Agent">
            <select value={agent} onChange={(event) => setAgent(event.target.value)}>
              <option value="">All agents</option>
              {agents.map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Run status">
            <select value={status} onChange={(event) => setStatus(event.target.value)}>
              <option value="">All statuses</option>
              {Object.entries(statuses).map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </select>
          </Field>
        </div>
      </section>
      <SpendingLimit />
      <Pricing pricing={data.pricing} runs={data.runs} prices={prices} />
      {runs.length === 0 ? (
        <section className="card analytics-panel">
          <p>{data.runs.length ? 'No runs match these filters.' : 'No model runs recorded yet.'}</p>
        </section>
      ) : (
        <>
          <dl className="analytics-summary" aria-label="Run summary">
            <div className="card">
              <dt>Runs</dt>
              <dd>{number(total.count)}</dd>
              <dd className="analytics-detail">{number(total.completed)} completed</dd>
            </div>
            <div className="card">
              <dt>Median duration</dt>
              <dd>{duration(total.median)}</dd>
              <dd className="analytics-detail">
                p95 {duration(total.p95)} · {number(total.timed)} timed
              </dd>
            </div>
            <div className="card">
              <dt>Reported tokens</dt>
              <dd>
                {number(total.input)} in · {number(total.output)} out
              </dd>
              <dd className="analytics-detail">
                {number(total.inputCount)} with input · {number(total.outputCount)} with output
              </dd>
            </div>
            <div className="card">
              <dt>Estimated cost (USD)</dt>
              <dd>{money(total.cost)}</dd>
              <dd className="analytics-detail">
                {number(total.estimated)} of {number(total.count)} covered
              </dd>
            </div>
          </dl>
          <section className="card analytics-panel" aria-labelledby="comparison-heading">
            <div className="playground-heading">
              <h2 id="comparison-heading">Model comparison</h2>
              <Field label="Sort by">
                <select value={sort} onChange={(event) => setSort(event.target.value)}>
                  <option value="count">Most runs</option>
                  <option value="p95">Highest p95 duration</option>
                  <option value="cost">Highest estimated cost</option>
                </select>
              </Field>
            </div>
            <section className="analytics-table-wrap" aria-label="Model metrics">
              <table className="analytics-table">
                <thead>
                  <tr>
                    <th scope="col">Model</th>
                    <th scope="col">Runs</th>
                    <th scope="col">Median</th>
                    <th scope="col">p95</th>
                    <th scope="col">Input tokens</th>
                    <th scope="col">Output tokens</th>
                    <th scope="col">Est. cost</th>
                  </tr>
                </thead>
                <tbody>
                  {models.map(({ model: entry, stats }) => (
                    <tr key={modelKey(entry)}>
                      <th scope="row">
                        {modelLabel(entry)}
                        <small>{providerLabels[entry.provider]}</small>
                      </th>
                      <td>
                        {number(stats.count)}
                        <small>{number(stats.completed)} completed</small>
                      </td>
                      <td>
                        {duration(stats.median)}
                        <small>{number(stats.timed)} timed</small>
                      </td>
                      <td>{duration(stats.p95)}</td>
                      <td>
                        {number(stats.input)}
                        <small>{number(stats.inputCount)} reported</small>
                      </td>
                      <td>
                        {number(stats.output)}
                        <small>{number(stats.outputCount)} reported</small>
                      </td>
                      <td>
                        {money(stats.cost)}
                        <small>
                          {number(stats.estimated)} of {number(stats.count)} covered
                        </small>
                        {stats.estimated > 0 &&
                          prices.get(modelKey(entry))?.source === 'bundled' && (
                            <small>Bundled rate</small>
                          )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          </section>
          <section className="card analytics-panel" aria-labelledby="trend-heading">
            <div className="playground-heading">
              <div>
                <h2 id="trend-heading">Daily trend</h2>
                <p className="form-description">Latest 14 days with activity · UTC</p>
              </div>
              <Field label="Trend metric">
                <select
                  value={trend}
                  onChange={(event) => {
                    const value = event.target.value;
                    setTrend(value === 'cost' || value === 'median' ? value : 'count');
                  }}
                >
                  {Object.entries(trendMetrics).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </Field>
            </div>
            <ul className="analytics-trend">
              {byDay.map(({ day, value }) => (
                <li key={day}>
                  <time dateTime={day}>{day}</time>
                  <meter aria-hidden="true" min={0} max={chartMax} value={value ?? 0} />
                  <span>
                    {trend === 'cost'
                      ? money(value)
                      : trend === 'median'
                        ? duration(value)
                        : number(value)}
                  </span>
                </li>
              ))}
            </ul>
          </section>
        </>
      )}
    </>
  );
}

export function AnalyticsPage() {
  const query = useQuery({
    queryKey: ['analytics'],
    queryFn: ({ signal }) => getAnalytics(signal),
  });
  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Analytics</h1>
          <p>Compare model usage, end-to-end run duration, and estimated cost across Studio.</p>
        </div>
        <button
          type="button"
          className="button secondary"
          disabled={query.isFetching}
          onClick={() => void query.refetch()}
        >
          <RefreshCw size={16} /> Refresh
        </button>
      </div>
      {query.isError ? (
        <ErrorPanel message="Could not load local analytics" onRetry={() => void query.refetch()} />
      ) : query.data ? (
        <AnalyticsReport data={query.data} />
      ) : (
        <Loading />
      )}
    </>
  );
}
