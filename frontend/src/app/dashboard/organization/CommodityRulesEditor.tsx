'use client';

import { useState, type FormEvent } from 'react';
import { Alert, Button, Input } from '@/components/base';
import { organizations, type CommodityRule } from '@/lib/api';
import { useCommodityGroups } from '@/lib/hooks/useCommodityGroups';

interface CommodityRulesEditorProps {
  initialRules: CommodityRule[];
  onSaved: (rules: CommodityRule[]) => void;
}

export function CommodityRulesEditor({ initialRules, onSaved }: CommodityRulesEditorProps) {
  const { data: groups, isError } = useCommodityGroups();
  const groupNames = [...new Set(groups?.map((group) => group.name))].sort();
  const [rules, setRules] = useState(initialRules);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [saved, setSaved] = useState(false);

  const changeRules = (next: CommodityRule[]) => {
    setRules(next);
    setError('');
    setSaved(false);
  };

  const updateRule = (index: number, changes: Partial<CommodityRule>) => {
    changeRules(rules.map((rule, position) => position === index ? { ...rule, ...changes } : rule));
  };

  const saveRules = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (saving || !groups) return;
    if (rules.some((rule) => !rule.pattern.trim())) {
      setError('Enter a match pattern for each rule.');
      return;
    }

    setSaving(true);
    setError('');
    setSaved(false);
    try {
      const settings = await organizations.updateSettings({ commodity_rules: rules });
      onSaved(settings.commodity_rules);
      setRules(settings.commodity_rules);
      setSaved(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save booking rules.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="lio-card p-6" aria-labelledby="booking-rules-heading">
      <h2 id="booking-rules-heading" className="text-xl font-semibold tracking-tight text-ink">Booking Rules</h2>
      <p className="mt-1 text-sm text-ink/55">
        Book new quote uploads into a commodity group. Match quote titles and line descriptions with words or a regular expression.
      </p>

      <form onSubmit={saveRules} className="mt-4 space-y-4">
        {isError && <Alert variant="error">Could not load commodity groups. Reload the page to retry.</Alert>}
        {error && <div role="alert"><Alert variant="error">{error}</Alert></div>}
        {saved && <div role="status"><Alert variant="success">Booking rules saved.</Alert></div>}
        {rules.length === 0 && <p className="text-sm text-ink/55">No booking rules configured.</p>}

        {rules.map((rule, index) => (
          <fieldset key={index} disabled={saving} className="rounded-xl border border-line px-4 pb-4">
            <legend className="px-1 text-sm font-medium text-ink">Rule {index + 1}</legend>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-[1fr_1fr_10rem]">
              <Input
                id={`booking-pattern-${index}`}
                label="Match pattern"
                placeholder="toner"
                value={rule.pattern}
                onChange={(event) => updateRule(index, { pattern: event.target.value })}
                required
              />
              <div>
                <label htmlFor={`booking-group-${index}`} className="mb-1.5 block text-sm font-medium text-ink/70">
                  Commodity group
                </label>
                <select
                  id={`booking-group-${index}`}
                  className="h-11 w-full rounded-xl border border-line bg-white px-3.5 text-sm text-ink focus:outline-none focus:ring-2 focus:ring-accent-deep/60 disabled:opacity-50"
                  value={rule.group}
                  onChange={(event) => updateRule(index, { group: event.target.value })}
                  disabled={!groups}
                  required
                >
                  <option value="">{groups ? 'Select a group' : 'Loading groups…'}</option>
                  {groupNames.map((name) => <option key={name}>{name}</option>)}
                </select>
              </div>
              <Input
                id={`booking-total-${index}`}
                label="Total below ($)"
                placeholder="Any total"
                type="number"
                min="0"
                step="any"
                value={rule.max_total ?? ''}
                onChange={(event) => updateRule(index, {
                  max_total: event.target.value === '' ? null : event.target.valueAsNumber,
                })}
              />
            </div>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              className="mt-2"
              aria-label={`Remove rule ${index + 1}`}
              onClick={() => changeRules(rules.filter((_, position) => position !== index))}
            >
              Remove
            </Button>
          </fieldset>
        ))}

        <div className="flex flex-wrap gap-3">
          <Button
            type="button"
            variant="outline"
            disabled={saving}
            onClick={() => changeRules([...rules, { pattern: '', group: '', max_total: null }])}
          >
            Add rule
          </Button>
          <Button type="submit" loading={saving} disabled={!groups}>Save booking rules</Button>
        </div>
      </form>
    </section>
  );
}
