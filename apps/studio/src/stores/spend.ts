// Everything in Studio that starts a GenAI run comes through here: a new figurine, a tweak, a batch, and making one
// again (the queue's Retry, the progress screen's Try again). It asks first when the run charges a paid service, or
// might; the rest start straight away, except making a finished figurine again, which always asks.
import { useConfirm } from './confirm.svelte';
import { useProfiles } from './profiles.svelte';
import type { JobRun } from './profiles.svelte';

interface Ask { title: string; body: string; label: string; testId: string; always?: boolean }

async function start(job: JobRun | null, figurines: number, q: Ask, run: () => unknown): Promise<void> {
  const each = await useProfiles().runCost(job);
  const credits = each === null ? null : each * figurines;
  if (credits === 0 && !q.always) return void (await run());
  const cost = credits === 0 ? ''
    : credits === null ? ' It may charge credits: its price could not be checked.'
    : ` It spends about ${credits} API credits ($${(credits / 100).toFixed(2)}).`;
  useConfirm().ask({
    title: q.title,
    body: `${q.body}${job?.genai_profile ? ` on ${job.genai_profile}` : ''}.${cost}`,
    actions: [{ label: credits ? `Spend ${credits} credits` : q.label, testId: q.testId, run }],
  });
}

/** A new figurine, a tweak of one, or a batch of them. */
export const firstRun = (job: JobRun | null, what: { title: string; body: string; figurines?: number }, run: () => unknown) =>
  start(job, what.figurines ?? 1, { title: what.title, body: what.body, label: 'Generate', testId: 'confirm-generate' }, run);

/** The same figurine again, from the start. */
export const rerun = (job: JobRun | null, name: string, finished: boolean, run: () => unknown) =>
  start(job, 1, {
    title: `Make ${name} again?`, body: `${finished ? 'It already finished. ' : ''}This makes a new figurine from the start`,
    label: 'Make it again', testId: 'confirm-retry', always: finished,
  }, run);
