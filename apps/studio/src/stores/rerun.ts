// Making a figurine again, from the queue (Retry) or its progress screen (Try again): asks first when that charges
// a paid service, or might, and always for one that already finished. The rest run straight away.
import { useConfirm } from './confirm.svelte';
import { useProfiles } from './profiles.svelte';
import type { JobRun } from './profiles.svelte';

export async function rerun(job: JobRun | null, name: string, finished: boolean, run: () => unknown): Promise<void> {
  const credits = await useProfiles().rerunCost(job);
  if (credits === 0 && !finished) return void (await run());
  const on = job?.genai_profile ? ` on ${job.genai_profile}` : '';
  const cost = credits === 0 ? ''
    : credits === null ? ' It may charge credits: its price could not be checked.'
    : ` It spends about ${credits} API credits ($${(credits / 100).toFixed(2)}).`;
  useConfirm().ask({
    title: `Make ${name} again?`,
    body: `${finished ? 'It already finished. ' : ''}This makes a new figurine from the start${on}.${cost}`,
    actions: [{ label: credits ? `Spend ${credits} credits` : 'Make it again', testId: 'confirm-retry', run }],
  });
}
