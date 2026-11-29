import { AlertCircle, CheckCircle2, Clock, Play, Square } from 'lucide-react';
import type { PlaygroundRun } from '../../api/client';
import { isActive } from '../../api/queries';
import type { DiagramNode } from './WorkflowDiagram';

export function runDiagramNodes(run: PlaygroundRun): DiagramNode[] {
  return run.events.map((event, index) => {
    const finished = event.stage === 'finished';
    const title =
      event.stage === 'accepted'
        ? 'Run accepted'
        : event.stage === 'model_started'
          ? run.provider === 'demo'
            ? 'Scripted demo started'
            : 'Model request started'
          : event.stage === 'model_finished'
            ? run.provider === 'demo'
              ? 'Scripted demo ended'
              : 'Model request ended'
            : event.stage === 'cancel_requested'
              ? 'Cancellation requested'
              : 'Run finished';
    const previous = run.events[index - 1];
    return {
      id: `${index}-${event.stage}`,
      title,
      subtitle: `+${event.elapsed_ms.toFixed(2)} ms`,
      icon:
        event.stage === 'cancel_requested'
          ? Square
          : finished
            ? run.status === 'FAILED'
              ? AlertCircle
              : run.status === 'CANCELLED'
                ? Square
                : CheckCircle2
            : event.stage === 'model_started'
              ? Play
              : Clock,
      tone:
        event.stage === 'cancel_requested'
          ? 'amber'
          : finished
            ? run.status === 'COMPLETED'
              ? 'green'
              : run.status === 'FAILED'
                ? 'red'
                : 'neutral'
            : index === run.events.length - 1 && isActive(run)
              ? 'blue'
              : 'neutral',
      description:
        'Recorded Playground event. The diagram only shows events returned by the backend.',
      fields: [
        { label: 'Stage', value: event.stage },
        { label: 'Elapsed since start', value: `${event.elapsed_ms.toFixed(2)} ms` },
        ...(previous
          ? [
              {
                label: 'Since previous event',
                value: `${(event.elapsed_ms - previous.elapsed_ms).toFixed(2)} ms`,
              },
            ]
          : []),
        ...(finished ? [{ label: 'Outcome', value: run.outcome ?? run.status }] : []),
      ],
    };
  });
}
