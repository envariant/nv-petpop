import { StudioApi } from '@petpop/core';
import { beforeEach, expect, test, vi } from 'vitest';
import { PROFILES } from '../mocks/handlers';
import { useConfirm } from './confirm.svelte';
import { useProfiles } from './profiles.svelte';
import { rerun } from './rerun';

const confirm = useConfirm();
beforeEach(() => {
  confirm.cancel();
  useProfiles().offered = null;
  vi.restoreAllMocks();
  vi.spyOn(StudioApi, 'profiles').mockResolvedValue(PROFILES as never);
});

test.each(['mock', 'tripo-manual'])('a failed one on %s runs straight away', async (genai_profile) => {
  const run = vi.fn();
  await rerun({ genai_profile }, 'Biscuit', false, run);
  expect(run).toHaveBeenCalledOnce();
  expect(confirm.question).toBeNull();
});

test('a paid one asks, with the price of its own pipeline and switches', async () => {
  const run = vi.fn();
  await rerun({ genai_profile: 'tripo', pipeline: 'multiview', options: { hd_texture: false, quad: true } }, 'Biscuit', false, run);
  expect(run).not.toHaveBeenCalled();
  expect(confirm.question?.body).toContain('about 50 API credits ($0.50)');
  confirm.choose(confirm.question!.actions[0]);
  expect(run).toHaveBeenCalledOnce();
});

test('one whose price cannot be told asks too', async () => {
  const run = vi.fn();
  await rerun({ genai_profile: 'gone' }, 'Biscuit', false, run);
  expect(confirm.question?.body).toContain('may charge');
  vi.spyOn(StudioApi, 'profiles').mockRejectedValue(new Error('down'));
  useProfiles().offered = null;
  confirm.cancel();
  await rerun({ genai_profile: 'tripo' }, 'Biscuit', false, run);
  expect(confirm.question?.body).toContain('may charge');
  expect(run).not.toHaveBeenCalled();
});

test('a finished one asks on a free profile, without a price', async () => {
  await rerun({ genai_profile: 'mock' }, 'Biscuit', true, vi.fn());
  expect(confirm.question?.body).toBe('It already finished. This makes a new figurine from the start on mock.');
});
