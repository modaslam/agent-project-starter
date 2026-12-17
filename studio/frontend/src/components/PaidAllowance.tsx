import { useCallback, useEffect, useRef, useState } from 'react';
import type { PlaygroundPlan } from '../api/client';
import { maxMoney, planMaxCost } from '../features/analytics/cost';

const sendLimit = 5;
type Grant = { revision: string; remaining: number };

export function usesPaidProvider(provider: PlaygroundPlan['provider'] | undefined) {
  return provider === 'openai' || provider === 'claude';
}

export function usePaidAllowance() {
  const grants = useRef(new Map<string, Grant>());
  const [visible, setVisible] = useState(grants.current);
  const update = useCallback((agent: string, grant?: Grant) => {
    const next = new Map(grants.current);
    if (grant) next.set(agent, grant);
    else next.delete(agent);
    grants.current = next;
    setVisible(next);
  }, []);
  const observe = useCallback(
    (agent: string, revision: string) => {
      const grant = grants.current.get(agent);
      if (grant && grant.revision !== revision) update(agent);
    },
    [update],
  );
  function count(plan: PlaygroundPlan | undefined) {
    const grant = plan && visible.get(plan.agent);
    return grant && grant.revision === plan?.revision ? grant.remaining : 0;
  }
  function spend(plan: PlaygroundPlan) {
    const grant = grants.current.get(plan.agent);
    if (!grant || grant.revision !== plan.revision || !grant.remaining) return false;
    update(
      plan.agent,
      grant.remaining > 1 ? { ...grant, remaining: grant.remaining - 1 } : undefined,
    );
    return true;
  }
  return {
    count,
    spend,
    observe,
    grant: (plan: PlaygroundPlan) =>
      update(plan.agent, { revision: plan.revision, remaining: sendLimit }),
    revoke: (plan: PlaygroundPlan) => update(plan.agent),
  };
}

export type PaidAllowance = ReturnType<typeof usePaidAllowance>;

export function PaidAllowanceControl({
  plan,
  allowance,
  disabled,
  onGrant,
  scope,
}: {
  plan: PlaygroundPlan;
  allowance: PaidAllowance;
  disabled: boolean;
  onGrant: () => void;
  scope: 'conversation' | 'collaboration';
}) {
  const remaining = allowance.count(plan);
  const { observe } = allowance;
  const sendCost = planMaxCost(plan);
  useEffect(() => observe(plan.agent, plan.revision), [observe, plan.agent, plan.revision]);
  return (
    <div className="provider-actions">
      {remaining ? (
        <>
          <span role="status">{remaining} approved paid sends remaining</span>
          <button type="button" className="button secondary" onClick={() => allowance.revoke(plan)}>
            Revoke allowance
          </button>
        </>
      ) : (
        <>
          <button
            type="button"
            className="button secondary"
            disabled={disabled}
            onClick={() => {
              onGrant();
              allowance.grant(plan);
            }}
          >
            Approve {sendLimit} paid sends to {plan.provider} · {plan.model}
          </button>
          <small>
            Applies to this {scope} and agent configuration while the view stays open. Each
            submitted attempt counts.{' '}
            {sendCost == null
              ? 'No price is saved for this model, so the maximum cost is unknown.'
              : `All ${sendLimit} together cost at most ${maxMoney(sendCost * sendLimit)}.`}
          </small>
        </>
      )}
    </div>
  );
}
