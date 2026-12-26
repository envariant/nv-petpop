// One story per Studio screen and overlay, with the top bar and fixture data. Story args stay primitive (named
// fixtures): the fixture names the store setup, which ScreenStory runs once mounted.
import type { Decorator, Meta, StoryObj } from '@storybook/svelte';
import type { Component } from 'svelte';
import { setStaffToken, type ParseResponse, type ProgressEvent } from '@petpop/core';
import ScreenStory from './ScreenStory.svelte';
import StoryFrame from './StoryFrame.svelte';
import LoginScreen from '../screens/Login.svelte';
import Offline from '../components/Offline.svelte';
import QueuePanel from '../components/QueuePanel.svelte';
import Confirm from '../components/Confirm.svelte';
import { useConfirm } from '../stores/confirm.svelte';
import { useSession, type Screen } from '../stores/session.svelte';
import { useCurate } from '../stores/curate.svelte';
import { useManual } from '../stores/manual.svelte';
import { MANUAL_TASKS } from '../mocks/manual';
import { BATCH, BUST_KIT, CORGI, PART_KIT, PART_KITS, PATTERN_ITEM, RELEASES, SPEC, VIEW_PREVIEWS, job } from './fixtures';
import { useParts } from '../stores/parts.svelte';

const ADMIN = { username: 'admin', role: 'admin' as const };
const built = { species: 'dog' as const, breed: CORGI, spec: SPEC };
const ev = (status: string, stage: string, pct: number, message: string, queue_position = 0) =>
  [{ job_id: 'j', status, stage, pct, message, queue_position, preview_url: null, preview_kind: null }] as unknown as ProgressEvent[];
const FLAVOUR = { patch: {}, changed_fields: [], personality: [], free_text_unmapped: 'best boy', parser: 'rules', llm_available: false, flavour_only: true, blocked: false, ms: 2 } as unknown as ParseResponse;

/** Each fixture sets up the stores for one story. */
const FIXTURES: Record<string, () => void> = {
  none: () => undefined,
  batchBuilder: () => {
    const c = useCurate();
    c.breeds = ['pug', 'beagle'];
    c.variants = ['preset', 'big_ears'];
    c.seeds = 2;
    c.batches = [{ ...BATCH, figurines: [] }];
  },
  batch: () => (useCurate().batch = BATCH),
  library: () => {
    const c = useCurate();
    c.kind = 'pattern';
    c.items = [PATTERN_ITEM];
    c.selected = PATTERN_ITEM;
  },
  releases: () => {
    useSession().user = ADMIN;
    setStaffToken('mock.admin');
    useCurate().releases = RELEASES;
  },
  manual: () => Object.assign(useManual(), { tasks: MANUAL_TASKS, pending: 3, selectedId: MANUAL_TASKS[1].task_id }),
  manualViews: () => Object.assign(useManual(), { tasks: MANUAL_TASKS, pending: 3, selectedId: MANUAL_TASKS[2].task_id }),
  dog: () => (useSession().species = 'dog'),
  parts: () => (useParts().kits = PART_KITS),
  rigging: () => Object.assign(useParts(), { kit: JSON.parse(JSON.stringify(PART_KIT)), target: { type: 'slot', slot: 'front_left' }, view: 'assembled', poseId: 'curious' }),
  bust: () => Object.assign(useParts(), { kit: JSON.parse(JSON.stringify(BUST_KIT)), bustOriginal: false }),
  built: () => Object.assign(useSession(), built),
  highlights: () => Object.assign(useSession(), built, { highlights: ['ears.shape', 'body.build', 'colour.markings'] }),
  brief: () => Object.assign(useSession(), built, { briefText: 'Biscuit is a chunky corgi with one ear that flops, loves snacks' }),
  briefFlavour: () => Object.assign(useSession(), built, { briefText: 'the best boy', parse: FLAVOUR }),
  queued: () => Object.assign(useSession(), built, { job: job('queued'), events: ev('queued', 'queued', 0, 'Waiting for the studio', 2) }),
  views: () => Object.assign(useSession(), built, { job: job('running'), previews: VIEW_PREVIEWS, events: ev('running', 'C', 45, 'Four views ready') }),
  failed: () => Object.assign(useSession(), built, { job: job('failed'), previews: VIEW_PREVIEWS, events: ev('failed', 'D', 55, 'Stage D failed') }),
  result: () => Object.assign(useSession(), built, { jobId: 'j_story', job: job('done') }),
  resultFallback: () => Object.assign(useSession(), built, { jobId: 'j_story', job: job('done', { fallback: 'parametric' }) }),
  resultPrinted: () => Object.assign(useSession(), built, { jobId: 'j_story', job: job('fulfilled'), ticket: 'PP-4821' }),
};

type Args = { screen: Screen; fixture?: string };

/** The app frame around every story, in the toolbar's visual direction. */
const withFrame: Decorator = (_story, ctx) => ({ Component: StoryFrame, props: { theme: ctx.globals.theme as string } });

const meta: Meta<Args> = {
  title: 'Studio/Screens',
  component: ScreenStory as never,
  decorators: [withFrame],
  render: (args) => ({ Component: ScreenStory, props: { screen: args.screen, setup: FIXTURES[args.fixture ?? 'none'] } }),
};
export default meta;
type Story = StoryObj<Args>;

export const Generate: Story = { args: { screen: 'generate', fixture: 'batchBuilder' } };
export const Review: Story = { args: { screen: 'review', fixture: 'batch' } };
export const Library: Story = { args: { screen: 'library', fixture: 'library' } };
export const Releases: Story = { args: { screen: 'releases', fixture: 'releases' } };
export const Manual: Story = { args: { screen: 'manual', fixture: 'manual' } };
export const ManualViews: Story = { args: { screen: 'manual', fixture: 'manualViews' } };
export const Parts: Story = { args: { screen: 'parts', fixture: 'parts' } };
export const Rigging: Story = { args: { screen: 'rigging', fixture: 'rigging' } };
export const RiggingBust: Story = { args: { screen: 'rigging', fixture: 'bust' } };
export const Species: Story = { args: { screen: 'species' } };
export const Breed: Story = { args: { screen: 'breed', fixture: 'dog' } };
export const Build: Story = { args: { screen: 'build', fixture: 'built' } };
export const BuildWithBriefHighlights: Story = { args: { screen: 'build', fixture: 'highlights' } };
export const Brief: Story = { args: { screen: 'brief', fixture: 'brief' } };
export const BriefFlavourOnly: Story = { args: { screen: 'brief', fixture: 'briefFlavour' } };
export const NameAndGenerate: Story = { args: { screen: 'name', fixture: 'built' } };
export const GeneratingQueued: Story = { args: { screen: 'generating', fixture: 'queued' } };
export const GeneratingViews: Story = { args: { screen: 'generating', fixture: 'views' } };
export const GeneratingFailed: Story = { args: { screen: 'generating', fixture: 'failed' } };
export const Result: Story = { args: { screen: 'result', fixture: 'result' } };
export const ResultFallback: Story = { args: { screen: 'result', fixture: 'resultFallback' } };
export const ResultSentToPrint: Story = { args: { screen: 'result', fixture: 'resultPrinted' } };

// any screen or overlay, whatever its props
const show = (c: Component<any>, props: Record<string, unknown> = {}, before?: () => void) => () => {
  before?.();
  return { Component: c, props };
};
export const Login: StoryObj = { render: show(LoginScreen, {}, () => (useSession().user = null)) };
export const LoginFailed: StoryObj = { render: show(LoginScreen, {}, () => Object.assign(useSession(), { user: null, loginError: 'Wrong username or password.' })) };
export const QueueOverlay: StoryObj = { render: show(QueuePanel) };
export const ConfirmOverlay: StoryObj = {
  render: show(Confirm, {}, () => useConfirm().ask({
    title: 'Save your changes?', body: 'Blaze has edits that are not saved yet.', cancel: 'Keep editing',
    actions: [{ label: 'Save', testId: 'confirm-save', run: () => undefined }, { label: 'Discard', testId: 'confirm-discard', run: () => undefined }],
  })),
};
export const OfflineOverlay: StoryObj = { render: show(Offline) };
