import { maxMoney } from '../features/analytics/cost';

export function MaxCost({ value }: { value: number | null | undefined }) {
  return value == null ? (
    <>No price is saved for this model, so its maximum cost is unknown. Add one in Analytics.</>
  ) : (
    <>
      It will cost <strong>at most {maxMoney(value)}</strong>.
    </>
  );
}
