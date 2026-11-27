import { Filter, RefreshCw, Search } from 'lucide-react';
import { useState } from 'react';
import { useWorkspace } from '../api/queries';
import { AgentTable, ErrorPanel, Loading } from '../components/ui';

export function Agents() {
  const query = useWorkspace();
  const [search, setSearch] = useState('');
  const [source, setSource] = useState('all');
  if (query.isError)
    return <ErrorPanel message="Agent catalog unavailable" onRetry={() => void query.refetch()} />;
  if (!query.data) return <Loading />;
  const agents = query.data.agents.filter(
    (agent) =>
      (source === 'all' || source === agent.source) &&
      agent.name.toLowerCase().includes(search.toLowerCase().trim()),
  );
  return (
    <>
      <div className="page-heading">
        <div>
          <span className="eyebrow">WORKSPACE / AGENTS</span>
          <h1>Agent library</h1>
          <p>Inspect the definitions and effective configurations in your workspace.</p>
        </div>
        <button
          type="button"
          className="button secondary"
          disabled={query.isFetching}
          onClick={() => void query.refetch()}
        >
          <RefreshCw className={query.isFetching ? 'spin' : ''} size={16} /> Refresh
        </button>
      </div>
      <section className="card">
        <div className="card-heading">
          <div>
            <h2>All agents</h2>
            <p>
              {agents.length} of {query.data.agents.length} definitions
            </p>
          </div>
        </div>
        <div className="filters">
          <label className="search-field">
            <Search size={17} />
            <span className="sr-only">Search agents</span>
            <input
              placeholder="Search agents…"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
          </label>
          <label className="filter-field">
            <Filter size={16} />
            <span className="sr-only">Source</span>
            <select value={source} onChange={(event) => setSource(event.target.value)}>
              <option value="all">All sources</option>
              <option value="builtin">Built-in</option>
              <option value="project">Project</option>
            </select>
          </label>
        </div>
        <AgentTable agents={agents} />
      </section>
      <div className="quiet-note">
        Agent management is read-only for this release. Use the runtime initializer to create
        definitions, then refresh this catalog.
      </div>
    </>
  );
}
