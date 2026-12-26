<script lang="ts">
  // The rigging workbench: the viewport on the left, the joints and the kit's settings on the right.
  // Select a torso slot (assembled view) or a part's own joint (part view); drag with the gizmo or type the numbers;
  // symmetry mirrors a left slot onto the right one. Poses: each leg's twist in thirds and the head's angles within its
  // limits. Commit freezes the kit as its next version. The torso, legs and tail may come from the shared
  // library; per variant, whether customers may choose it on this breed and its stretch (first the size guess); each
  // pose may swap variants in (sitting folds the hind legs); the breed's default texture. Each torso
  // variant has named presets, the customers' shape choices; the preset previewed sets the torso's stretch and, for a
  // shared torso or any preset but the default, the selected socket's offset (move and turn) on this breed. Decision
  // 152: a head-only kit is a bust, shown painted with its colour regions; its panel is its colours, its region masks
  // and the commit (no joints, variants or poses: those are for figures).
  import type { Pose } from '@petpop/core';
  import { LEG_SLOTS, SLOTS, SLOT_KIND, headProblems, type Kind, type Slot } from '@petpop/scene';
  import { Chip, PButton, PRow, PSection, PTitle, cx } from '@petpop/ui-svelte';
  import { useParts } from '../stores/parts.svelte';
  import { useSession } from '../stores/session.svelte';
  import Notice from '../components/Notice.svelte';
  import RigView from '../components/RigView.svelte';
  import TextureEditor from '../components/TextureEditor.svelte';
  import BustView from '../components/BustView.svelte';
  import BustRegions from '../components/BustRegions.svelte';
  import LazyInput from '../components/LazyInput.svelte';
  const ps = useParts();
  const s = useSession();
  const KINDS: Kind[] = ['head', 'torso', 'front_leg', 'hind_leg', 'tail'];
  const label = (x: string) => x.replace(/_/g, ' ');
  const head = $derived(ps.partOf('head'));
  const limits = $derived(head?.limits ?? { yaw: [-35, 35], pitch: [-25, 25], roll: [-20, 20] });

  // the selected joint's numbers
  const sel = $derived.by(() => {
    if (ps.target.type === 'slot') {
      const a = ps.torso?.attachments?.[ps.target.slot];
      return a ? { point: a.position, axis: a.axis, twist: a.twist ?? 0, guess: ps.torso?.guess[ps.target.slot] } : null;
    }
    const p = ps.selectedPart;
    return p?.joint ? { point: p.joint.pivot, axis: p.joint.axis, twist: p.joint.twist ?? 0, guess: p.guess.joint } : null;
  });
  function setNumber(which: 'point' | 'axis' | 'twist', i: number, raw: string) {
    const v = Number(raw);
    if (!Number.isFinite(v) || !sel) return;
    const point = [...sel.point];
    const axis = [...sel.axis];
    let twist = sel.twist;
    if (which === 'point') point[i] = v;
    else if (which === 'axis') axis[i] = v;
    else twist = v;
    if (ps.target.type === 'slot') {
      ps.setAttachment(ps.target.slot, { position: point, axis, twist });
      void ps.saveTorso();
    } else {
      ps.setJoint(ps.target.partId, { pivot: point, axis, twist });
      void ps.saveJoint(ps.target.partId);
    }
  }

  // poses
  const poses = $derived<Pose[]>(ps.kit?.poses ?? []);
  function savePoses(next: Pose[], defaultPose?: string) {
    void ps.setup({ poses: next, ...(defaultPose ? { default_pose: defaultPose } : {}) });
  }
  function setLeg(p: Pose, slot: (typeof LEG_SLOTS)[number], k: 0 | 1 | 2) {
    const sym = ps.kit?.symmetry ?? true;
    const pair = { front_left: 'front_right', front_right: 'front_left', hind_left: 'hind_right', hind_right: 'hind_left' }[slot] as typeof slot;
    const legs = { ...p.legs, [slot]: k, ...(sym ? { [pair]: k } : {}) };
    savePoses(poses.map((x) => (x.pose_id === p.pose_id ? { ...x, legs } : x)));
  }
  function setHead(p: Pose, axis: 'yaw' | 'pitch' | 'roll', raw: string) {
    savePoses(poses.map((x) => (x.pose_id === p.pose_id ? { ...x, head: { ...x.head, [axis]: Number(raw) } } : x)));
  }
  function addPose() {
    const n = poses.length + 1;
    savePoses([...poses, { pose_id: `pose_${n}`, label: `Pose ${n}`, legs: {}, head: {}, variants: {} }]);
  }
  function removePose(id: string) {
    if (poses.length > 1) savePoses(poses.filter((p) => p.pose_id !== id));
  }
  function setLimit(axis: 'yaw' | 'pitch' | 'roll', i: 0 | 1, raw: string) {
    if (!head) return;
    const next = { ...limits, [axis]: [...limits[axis]] };
    next[axis][i] = Number(raw);
    void ps.save(head.part_id, { limits: next });
  }
  // variants: offered to customers, stretched to this breed
  const previewed = (kind: Kind) => ps.partOf(kind);
  const stretchOf = (kind: Kind) => (kind === 'torso' ? ps.preset?.stretch : previewed(kind)?.stretch) ?? [1, 1, 1];
  function setStretchAxis(kind: Kind, i: number, raw: string) {
    const p = previewed(kind);
    const v = Number(raw);
    if (!p || !Number.isFinite(v) || v <= 0) return;
    const next = [...stretchOf(kind)] as [number, number, number];
    next[i] = v;
    if (kind === 'torso') void ps.setPresetStretch(next);
    else void ps.setStretch(p, next);
  }
  const canReset = (kind: Kind) => (kind === 'torso' && ps.preset?.preset_id !== 'default' ? true : !!previewed(kind)?.stretch_edited);
  function resetStretch(kind: Kind) {
    if (kind === 'torso') void ps.setPresetStretch(null);
    else if (previewed(kind)) void ps.setStretch(previewed(kind)!, null);
  }

  // the selected socket's offset on this breed
  const offset = $derived.by(() => {
    if (ps.target.type !== 'slot' || !ps.offsetMode) return null;
    const o = ps.preset?.sockets?.[ps.target.slot];
    return { translate: o?.translate ?? [0, 0, 0], rotate: o?.rotate ?? [0, 0, 0] };
  });
  function setOffsetNumber(which: 'translate' | 'rotate', i: number, raw: string) {
    const v = Number(raw);
    if (!Number.isFinite(v) || !offset || ps.target.type !== 'slot') return;
    const next = { translate: [...offset.translate], rotate: [...offset.rotate] };
    next[which][i] = v;
    ps.setOffset(ps.target.slot, next);
    void ps.saveOffsets();
  }
  const multi = $derived(KINDS.filter((k) => (ps.kit?.allowed?.[k] ?? []).length > 1));
  function setPoseVariant(p: Pose, kind: Kind, v: string) {
    const variants = { ...(p.variants ?? {}) };
    if (v) variants[kind] = v;
    else delete variants[kind];
    savePoses(poses.map((x) => (x.pose_id === p.pose_id ? { ...x, variants } : x)));
  }
  const AXES = ['yaw', 'pitch', 'roll'] as const;
  const BOUNDS = [0, 1] as const;
  /** What x, y and z are, over every row of three numbers. */
  const XYZ = ['x · sideways', 'y · up', 'z · forward'];
  let panel: HTMLElement | undefined = $state();
  const SECTIONS = $derived([
    { id: 'rig-joints', title: 'Joints' }, { id: 'rig-variants', title: 'Variants' },
    ...(ps.kit?.breed_id !== 'shared' ? [{ id: 'rig-texture', title: 'Texture' }] : []),
    ...(head ? [{ id: 'rig-limits', title: 'Head limits' }] : []), { id: 'rig-poses', title: 'Poses' },
  ]);
  const goTo = (id: string) => panel?.querySelector(`[data-testid="${id}"]`)?.scrollIntoView({ block: 'start', behavior: 'smooth' });
  const SLOT_LIST = SLOTS as Slot[];
  const THIRDS = [0, 1, 2] as const;
  const conf = (c?: number) => (c == null ? '' : c >= 0.8 ? 'bg-success/20' : c >= 0.5 ? 'bg-line' : 'bg-danger/20');
</script>

{#if ps.kit}
  <div class="flex h-full flex-col lg:flex-row" data-testid="rigging" data-mode={ps.bust ? 'bust' : 'figure'}>
    <div class="relative h-[45vh] shrink-0 border-b-2 border-line bg-card/60 lg:h-auto lg:flex-1 lg:border-b-0 lg:border-r-2">
      {#if ps.bust}
        <BustView />
        <div class="absolute left-3 top-3 flex flex-wrap gap-2">
          <Chip selected={!ps.bustOriginal} testId="bust-regions-view" onclick={() => (ps.bustOriginal = false)}>Colour regions</Chip>
          <Chip selected={ps.bustOriginal} testId="bust-original-view" onclick={() => (ps.bustOriginal = true)}>Original texture</Chip>
        </div>
      {:else}
        <RigView />
      {/if}
      {#if !ps.bust}
        <div class="absolute left-3 top-3 flex flex-wrap gap-2">
          <Chip selected={ps.view === 'assembled'} testId="view-assembled" onclick={() => (ps.view = 'assembled')}>Assembled</Chip>
          <Chip selected={ps.view === 'part'} testId="view-part" onclick={() => (ps.view = 'part')}>Part</Chip>
          <Chip selected={ps.gizmo === 'translate'} testId="gizmo-move" onclick={() => (ps.gizmo = 'translate')}>Move</Chip>
          <Chip selected={ps.gizmo === 'rotate'} testId="gizmo-rotate" onclick={() => (ps.gizmo = 'rotate')}>Rotate</Chip>
          <Chip selected={ps.clay} testId="view-clay" onclick={() => (ps.clay = !ps.clay)}>Clay</Chip>
        </div>
      {/if}
    </div>
    <div class="flex min-h-0 flex-1 flex-col lg:w-[30rem] lg:flex-none">
    {#if !ps.bust}
      <nav class="flex shrink-0 flex-wrap gap-1 border-b-2 border-line px-4 py-2 text-base" aria-label="Sections" data-testid="rig-nav">
        {#each SECTIONS as x (x.id)}<button class="rounded-full bg-card px-3 py-1.5 shadow-soft" data-testid="go-{x.id}" onclick={() => goTo(x.id)}>{x.title}</button>{/each}
      </nav>
    {/if}
    <div bind:this={panel} class="pp-scroll min-h-0 flex-1 overflow-y-auto px-4 pb-8 pt-4">
      <button class="mb-2 text-base text-muted underline" data-testid="rig-back" onclick={() => s.go('parts')}>‹ All kits</button>
      <PTitle sub="{ps.kit.version ? `Kit v${ps.kit.version}` : 'Not committed yet'}{ps.kit.dirty ? ' · changes to commit' : ''}">{ps.kit.breed_label}</PTitle>
      <Notice error={ps.error} notice={ps.notice} prefix="rig" />

      {#if ps.bust}
        <p class="mb-3 text-sm text-muted" data-testid="bust-note">A head on its own: sold as a bust (the head on the base disc), the customer choosing its colours.</p>
        <PSection title="Colours" testId="rig-texture">
          <TextureEditor regions />
        </PSection>
        <PSection title="Colour regions" testId="bust-regions-section">
          <BustRegions />
        </PSection>
      {:else}
      <PSection title="Joints" testId="rig-joints">
        <label class="mb-2 flex items-center gap-2 text-base">
          <input type="checkbox" checked={ps.kit.symmetry} data-testid="rig-symmetry" onchange={(e) => ps.setup({ symmetry: e.currentTarget.checked })} />
          Symmetry (mirror left and right, keep the head and tail on the centre line)
        </label>
        <div class="flex flex-col gap-1">
          {#each SLOT_LIST as slot (slot)}
            <button data-testid="joint-slot-{slot}"
              class={cx('hit flex items-center justify-between rounded-xl px-3 py-1.5 text-left text-base', ps.target.type === 'slot' && ps.target.slot === slot ? 'bg-accent text-on-accent' : 'bg-card')}
              onclick={() => ps.select({ type: 'slot', slot })}>
              <span>Torso · {label(slot)}</span>
              <span class={['rounded-full px-2 text-xs text-ink', conf(ps.torso?.guess[slot]?.confidence)]}>{ps.torso?.guess[slot]?.method}</span>
            </button>
          {/each}
          {#each KINDS.filter((k) => k !== 'torso') as kind (kind)}
            <button data-testid="joint-part-{kind}"
              class={cx('hit flex items-center justify-between rounded-xl px-3 py-1.5 text-left text-base', ps.target.type === 'part' && ps.target.partId === ps.partOf(kind)?.part_id ? 'bg-accent text-on-accent' : 'bg-card')}
              onclick={() => ps.partOf(kind) && ps.select({ type: 'part', partId: ps.partOf(kind)!.part_id })}>
              <span>{label(kind)} pivot {#if ps.partOf(kind)?.edited}<i class="text-xs">(edited)</i>{/if}</span>
              <span class={['rounded-full px-2 text-xs text-ink', conf(ps.partOf(kind)?.guess.joint?.confidence)]}>{ps.partOf(kind)?.guess.joint?.method ?? 'missing'}</span>
            </button>
          {/each}
        </div>
      </PSection>

      {#if offset && ps.target.type === 'slot'}
        <PSection title="Socket offset · {label(ps.target.slot)}" testId="rig-offset">
          <p class="mb-1 text-xs text-muted">This breed's move of the torso's socket, preset “{ps.preset?.label}”.</p>
          <div class="grid grid-cols-[4.5rem_1fr_1fr_1fr] items-center gap-1 text-sm">
            <span></span>{#each XYZ as t (t)}<span class="text-xs text-muted">{t}</span>{/each}
            <span>Move mm</span>
            {#each [0, 1, 2] as i (`t${i}`)}
              <LazyInput type="number" step="0.5" value={offset.translate[i]} aria-label="Move {XYZ[i]}" data-testid="rig-offset-t-{i}"
                class="min-w-0 rounded-lg border-2 border-line bg-paper px-2 py-1" oncommit={(v) => setOffsetNumber('translate', i, v)} />
            {/each}
            <span>Turn °</span>
            {#each [0, 1, 2] as i (`r${i}`)}
              <LazyInput type="number" step="1" value={Number(offset.rotate[i]).toFixed(1)} aria-label="Turn {XYZ[i]}" data-testid="rig-offset-r-{i}"
                class="min-w-0 rounded-lg border-2 border-line bg-paper px-2 py-1" oncommit={(v) => setOffsetNumber('rotate', i, v)} />
            {/each}
          </div>
        </PSection>
      {/if}

      {#if sel && !(offset && ps.target.type === 'slot')}
        <PSection title="Selected joint" testId="rig-selected">
          <div class="grid grid-cols-[4.5rem_1fr_1fr_1fr] items-center gap-1 text-sm">
            <span></span>{#each XYZ as t (t)}<span class="text-xs text-muted">{t}</span>{/each}
            <span>{ps.target.type === 'slot' ? 'Position' : 'Pivot'}</span>
            {#each [0, 1, 2] as i (`p${i}`)}
              <LazyInput type="number" step="0.5" value={sel.point[i]} aria-label="Position {XYZ[i]}" data-testid="rig-point-{i}"
                class="min-w-0 rounded-lg border-2 border-line bg-paper px-2 py-1" oncommit={(v) => setNumber('point', i, v)} />
            {/each}
            <span>Axis</span>
            {#each [0, 1, 2] as i (`a${i}`)}
              <LazyInput type="number" step="0.05" value={Number(sel.axis[i]).toFixed(3)} aria-label="Axis {XYZ[i]}" data-testid="rig-axis-{i}"
                class="min-w-0 rounded-lg border-2 border-line bg-paper px-2 py-1" oncommit={(v) => setNumber('axis', i, v)} />
            {/each}
            <span>Twist °</span>
            <input type="range" min="0" max="359" value={sel.twist} class="col-span-2" data-testid="rig-twist" onchange={(e) => setNumber('twist', 0, e.currentTarget.value)} />
            <span>{Math.round(sel.twist)}</span>
          </div>
          {#if sel.guess}<p class="mt-1 text-xs text-muted">First guess: {sel.guess.method}, confidence {Math.round(sel.guess.confidence * 100)}%</p>{/if}
          {#if ps.target.type === 'part'}
            <PButton variant="ghost" testId="rig-reguess" onclick={() => ps.target.type === 'part' && ps.reguess(ps.target.partId)}>Back to the first guess</PButton>
          {/if}
        </PSection>
      {/if}

      <PSection title="Variants" testId="rig-variants">
        <p class="mb-2 text-xs text-muted">★ default · ⧉ from the shared library · faded: not offered on this breed</p>
        {#each KINDS as kind (kind)}
          <div class="mb-2 text-base" data-testid="variants-{kind}">
            <div class="flex flex-wrap items-center gap-2">
              <span class="w-24 text-muted">{label(kind)}</span>
              <PRow>
                {#each ps.kit.parts.filter((x) => x.kind === kind) as p (p.part_id)}
                  <Chip selected={ps.variantOf(kind) === p.variant}
                    testId="variant-{kind}-{p.variant}" onclick={() => (ps.preview = { ...ps.preview, [kind]: p.variant })}>
                    <span class={ps.allowed(kind, p.variant) ? '' : 'opacity-50'}>{p.shared ? '⧉ ' : ''}{p.label}{ps.kit.defaults[kind] === p.variant ? ' ★' : ''}</span>
                  </Chip>
                {/each}
              </PRow>
              {#if ps.kit.defaults[kind] !== ps.variantOf(kind)}
                <button class="text-sm underline" data-testid="variant-default-{kind}"
                  onclick={() => ps.setup({ defaults: { [kind]: ps.variantOf(kind) } })}>make default</button>
              {/if}
            </div>
            {#if previewed(kind)}
              <div class="ml-10 mt-1 flex flex-wrap items-center gap-2 text-sm">
                <label class="flex items-center gap-1">
                  <input type="checkbox" checked={ps.allowed(kind, previewed(kind)!.variant)} disabled={ps.kit.defaults[kind] === previewed(kind)!.variant || !previewed(kind)!.shared}
                    data-testid="variant-allow-{kind}" onchange={(e) => ps.setAllowed(kind, previewed(kind)!.variant, e.currentTarget.checked)} />
                  offered
                </label>
                <span class="text-muted">stretch</span>
                {#each [0, 1, 2] as i (i)}
                  <label class="flex items-center gap-1"><span class="text-xs text-muted">{['wide', 'tall', 'long'][i]}</span>
                  <LazyInput type="number" step="0.05" min="0.05" value={Number(stretchOf(kind)[i] ?? 1).toFixed(2)}
                    data-testid="stretch-{kind}-{i}" title={['side to side', 'up', 'front to back'][i]}
                    class="w-12 rounded-lg border-2 border-line bg-paper px-1 py-0.5" oncommit={(v) => setStretchAxis(kind, i, v)} /></label>
                {/each}
                {#if canReset(kind)}
                  <button class="underline" data-testid="stretch-reset-{kind}" onclick={() => resetStretch(kind)}>
                    {kind === 'torso' && ps.preset?.preset_id !== 'default' ? 'as standard' : 'size guess'}
                  </button>
                {/if}
              </div>
            {/if}
            {#if kind === 'torso' && ps.torso}
              <div class="ml-10 mt-1 flex flex-wrap items-center gap-2 text-sm" data-testid="torso-presets">
                <span class="text-muted">shapes</span>
                {#each ps.presets as p (p.preset_id)}
                  <Chip selected={ps.preset?.preset_id === p.preset_id} testId="preset-{p.preset_id}"
                    onclick={() => (ps.presetId = p.preset_id)}>{p.label}</Chip>
                {/each}
                <button class="underline" data-testid="preset-add" onclick={() => ps.addPreset()}>add</button>
                {#if ps.preset && ps.preset.preset_id !== 'default'}
                  {#key ps.preset.preset_id}
                    <LazyInput value={ps.preset.label} class="w-28 rounded-lg border-2 border-line bg-paper px-1 py-0.5" data-testid="preset-label"
                      oncommit={(v) => ps.renamePreset(ps.preset!.preset_id, v)} />
                  {/key}
                  <button class="underline" data-testid="preset-remove" onclick={() => ps.removePreset(ps.preset!.preset_id)}>remove</button>
                {/if}
              </div>
            {/if}
          </div>
        {/each}
      </PSection>

      {#if ps.kit.breed_id !== 'shared'}
        <PSection title="Default texture" testId="rig-texture">
          <TextureEditor />
        </PSection>
      {/if}

      {#if head}
        <PSection title="Head limits (degrees)" testId="rig-limits">
          <div class="mb-1 grid grid-cols-[4rem_1fr_1fr] gap-2 text-xs text-muted"><span></span><span>lowest</span><span>highest</span></div>
          {#each AXES as ax (ax)}
            <div class="mb-1 grid grid-cols-[4rem_1fr_1fr] items-center gap-2 text-sm">
              <span>{ax}</span>
              {#each BOUNDS as i (i)}
                <LazyInput type="number" step="5" value={limits[ax][i]} data-testid="limit-{ax}-{i}"
                  class="min-w-0 rounded-lg border-2 border-line bg-paper px-2 py-1" oncommit={(v) => setLimit(ax, i, v)} />
              {/each}
            </div>
          {/each}
        </PSection>
      {/if}

      <PSection title="Poses" testId="rig-poses">
        {#each poses as p (p.pose_id)}
          <div class="mb-3 rounded-tile bg-card p-3 shadow-soft" data-testid="pose-{p.pose_id}">
            <div class="mb-2 flex items-center gap-2">
              <LazyInput value={p.label} class="min-w-0 flex-1 rounded-lg border-2 border-line bg-paper px-2 py-1 text-base" data-testid="pose-label-{p.pose_id}"
                oncommit={(v) => savePoses(poses.map((x) => (x.pose_id === p.pose_id ? { ...x, label: v } : x)))} />
              <Chip selected={(ps.poseId ?? ps.kit.default_pose) === p.pose_id} testId="pose-preview-{p.pose_id}" onclick={() => (ps.poseId = p.pose_id)}>Preview</Chip>
              <Chip selected={ps.kit.default_pose === p.pose_id} testId="pose-default-{p.pose_id}" onclick={() => savePoses(poses, p.pose_id)}>Default</Chip>
              {#if poses.length > 1}<button class="text-sm underline" data-testid="pose-remove-{p.pose_id}" onclick={() => removePose(p.pose_id)}>Remove</button>{/if}
            </div>
            {#each LEG_SLOTS as leg (leg)}
              <div class="flex items-center gap-2 text-sm">
                <span class="w-24">{label(leg)}</span>
                {#each THIRDS as k (k)}
                  <Chip selected={(p.legs?.[leg] ?? 0) === k} testId="pose-{p.pose_id}-{leg}-{k}" onclick={() => setLeg(p, leg, k)}>{k * 120}°</Chip>
                {/each}
              </div>
            {/each}
            {#each AXES as ax (ax)}
              <div class="flex items-center gap-2 text-sm">
                <span class="w-24">head {ax}</span>
                <input type="range" min={limits[ax][0]} max={limits[ax][1]} value={p.head?.[ax] ?? 0} class="flex-1" data-testid="pose-{p.pose_id}-head-{ax}"
                  onchange={(e) => setHead(p, ax, e.currentTarget.value)} />
                <span class="w-10 text-right">{p.head?.[ax] ?? 0}</span>
              </div>
            {/each}
            {#each multi as kind (kind)}
              <div class="flex items-center gap-2 text-sm">
                <span class="w-24">{label(kind)}</span>
                <select value={p.variants?.[kind] ?? ''} class="rounded-lg border-2 border-line bg-paper px-2 py-0.5" data-testid="pose-{p.pose_id}-variant-{kind}"
                  onchange={(e) => setPoseVariant(p, kind, e.currentTarget.value)}>
                  <option value="">the default</option>
                  {#each ps.kit.allowed?.[kind] ?? [] as v (v)}<option value={v}>{label(v)}</option>{/each}
                </select>
              </div>
            {/each}
            {#each headProblems(p, limits) as w (w)}<p class="text-xs text-danger">{w}</p>{/each}
          </div>
        {/each}
        <PButton variant="soft" testId="pose-add" onclick={addPose}>Add a pose</PButton>
      </PSection>

      {/if}

      {#if !ps.bust}<p class="text-xs text-muted">Slots: {SLOTS.map((x) => `${label(x)} (${label(SLOT_KIND[x])})`).join(', ')}.</p>{/if}
    </div>
    <!-- always in view: undo, what stands in the way of a commit, and the commit -->
    <div class="shrink-0 border-t-2 border-line bg-paper px-4 py-3" data-testid="rig-commit">
      {#if ps.kit.problems.length}
        <ul class="pp-scroll mb-2 max-h-24 list-disc overflow-y-auto pl-5 text-sm text-danger" data-testid="rig-problems">
          {#each ps.kit.problems as p (p)}<li>{p}</li>{/each}
        </ul>
      {/if}
      <div class="flex items-center gap-3">
        <PButton variant="soft" disabled={ps.busy || !ps.canUndo} testId="rig-undo" onclick={() => ps.undo()}>↶ Undo</PButton>
        <PButton class="flex-1" disabled={ps.busy || !!ps.kit.problems.length || !ps.kit.dirty} testId="rig-commit-button" onclick={() => ps.commit()}>
          Commit kit v{ps.kit.version + 1}
        </PButton>
      </div>
      <p class="mt-1 text-xs text-muted">Changes save as you make them. Commit makes them a version a release can ship.</p>
    </div>
    </div>
  </div>
{/if}
