<script lang="ts">
  // Shape for a figure of part kits: the body (each torso the breed offers, in each of its shapes), the
  // legs, tail and head when the breed offers more than one, and the pose. Each choice re-places the parts at once.
  import { offered, partOf, type Kind } from '@petpop/scene';
  import { Chip, PRow, PSection, Tile } from '@petpop/ui-svelte';
  import { useDesign } from '../../stores/design.svelte';
  const d = useDesign();
  const kit = $derived(d.kit!);
  const c = $derived(d.kitComposition!);
  const KIND_LABEL: Partial<Record<Kind, string>> = { head: 'Head', front_leg: 'Front legs', hind_leg: 'Back legs', tail: 'Tail' };
  const bodies = $derived(offered(kit, 'torso').flatMap((v) => {
    const part = partOf(kit, 'torso', v);
    const presets = part?.presets?.length ? part.presets : [{ preset_id: 'default', label: 'Standard' }];
    return presets.map((p) => ({ variant: v, preset: p.preset_id, label: presets.length > 1 && p.preset_id !== 'default' ? `${part?.label ?? v} · ${p.label}` : part?.label ?? v }));
  }));
  // a variant a pose swaps in (the sitting hind legs) comes with that pose, not on its own
  const posed = $derived(new Set(kit.poses.flatMap((p) => Object.values(p.variants ?? {}))));
  const kinds = $derived((['front_leg', 'hind_leg', 'tail', 'head'] as Kind[])
    .map((k) => ({ kind: k, variants: offered(kit, k).filter((v) => !posed.has(v)) }))
    .filter((x) => x.variants.length > 1));
  const label = (kind: Kind, v: string) => partOf(kit, kind, v)?.label ?? v.replace(/_/g, ' ');
</script>

<PSection title="Body" testId="kit-bodies">
  <div class="grid grid-cols-[repeat(auto-fill,minmax(7rem,1fr))] gap-2">
    {#each bodies as b (`${b.variant}-${b.preset}`)}
      <Tile label={b.label} testId="kit-body-{b.variant}-{b.preset}"
        selected={c.variants.torso === b.variant && c.preset_id === b.preset} onclick={() => d.setTorso(b.variant, b.preset)} />
    {/each}
  </div>
</PSection>
{#each kinds as k (k.kind)}
  <PSection title={KIND_LABEL[k.kind]!} testId="kit-kind-{k.kind}">
    <PRow>
      {#each k.variants as v (v)}
        <Chip selected={c.variants[k.kind] === v} testId="kit-{k.kind}-{v}" onclick={() => d.setKitVariant(k.kind, v)}>{label(k.kind, v)}</Chip>
      {/each}
    </PRow>
  </PSection>
{/each}
{#if kit.poses.length > 1}
  <PSection title="Pose" testId="kit-poses">
    <PRow>
      {#each kit.poses as p (p.pose_id)}
        <Chip selected={c.pose_id === p.pose_id} testId="kit-pose-{p.pose_id}" onclick={() => d.setPose(p.pose_id)}>{p.label}</Chip>
      {/each}
    </PRow>
  </PSection>
{/if}
