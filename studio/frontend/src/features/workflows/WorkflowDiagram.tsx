import type { LucideIcon } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router';
import { Badge } from '../../components/ui';
import './WorkflowDiagram.css';

export type DiagramNode = {
  id: string;
  title: string;
  subtitle: string;
  icon: LucideIcon;
  tone?: 'neutral' | 'green' | 'amber' | 'red' | 'blue';
  description: string;
  fields: { label: string; value: string }[];
  link?: { to: string; label: string };
};

export function WorkflowDiagram({
  nodes,
  layout,
  label,
}: {
  nodes: DiagramNode[];
  layout: 'branches' | 'sequence';
  label: string;
}) {
  const [selected, setSelected] = useState<string>();
  const root = nodes[0];
  if (!root) return null;
  const active = nodes.find((node) => node.id === selected) ?? root;
  function nodeCard(node: DiagramNode) {
    const Icon = node.icon;
    return (
      <button
        key={node.id}
        type="button"
        className={`workflow-node workflow-node-${node.tone ?? 'neutral'}`}
        aria-pressed={node.id === active.id}
        onClick={() => setSelected(node.id)}
      >
        <span className="workflow-node-icon">
          <Icon size={20} aria-hidden="true" />
        </span>
        <span className="workflow-node-copy">
          <strong>{node.title}</strong>
          <small>{node.subtitle}</small>
        </span>
      </button>
    );
  }
  return (
    <div className="workflow-layout">
      <section className="workflow-canvas" aria-label={label}>
        <div className="workflow-canvas-label">
          <Badge tone="blue">Read-only</Badge>
          <span>Select a node to inspect it</span>
        </div>
        {layout === 'branches' ? (
          <div className="workflow-tree">
            <div className="workflow-root">{nodeCard(root)}</div>
            <div className="workflow-branches">
              {nodes.slice(1).map((node) => (
                <div className="workflow-branch" key={node.id}>
                  {nodeCard(node)}
                </div>
              ))}
            </div>
          </div>
        ) : (
          <ol className="workflow-sequence">
            {nodes.map((node) => (
              <li className="workflow-step" key={node.id}>
                {nodeCard(node)}
              </li>
            ))}
          </ol>
        )}
      </section>
      <aside className="card workflow-inspector" aria-label="Node details">
        <div className="workflow-inspector-label">NODE DETAILS</div>
        <h3>{active.title}</h3>
        <p>{active.description}</p>
        <dl>
          {active.fields.map((field) => (
            <div className="workflow-field" key={field.label}>
              <dt>{field.label}</dt>
              <dd>{field.value}</dd>
            </div>
          ))}
        </dl>
        {active.link && (
          <Link className="button secondary" to={active.link.to}>
            {active.link.label}
          </Link>
        )}
      </aside>
    </div>
  );
}
