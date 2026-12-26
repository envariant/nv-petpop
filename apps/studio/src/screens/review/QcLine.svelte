<script lang="ts">
  import type { LibraryCandidate } from '@petpop/core';
  let { c }: { c: LibraryCandidate } = $props();
  type Qc = { symmetry_mm?: number; boundary_strain?: number; self_intersections?: number; reasons?: string[]; segmentation_valid?: boolean; print_watertight?: boolean; figure_tris?: number | null };
  const q = $derived(c.qc as Qc);
  // A curated figurine is a mesh of its own: its QC is the segmentation and the print checks.
  const text = $derived(
    q.segmentation_valid !== undefined
      ? `parts ${q.segmentation_valid ? 'labelled' : 'not labelled'} · ${q.print_watertight ? 'watertight' : 'leaky'} · ${q.figure_tris ?? '?'} tris`
      : `sym ${q.symmetry_mm?.toFixed(2)} mm · strain ${q.boundary_strain?.toFixed(2)} · x ${q.self_intersections}`,
  );
</script>

<span class={['text-sm md:text-base', c.auto_rejected ? 'text-accent2' : 'text-muted']} title={(q.reasons ?? []).join('; ')}>
  {text}{c.auto_rejected ? ` · ${(q.reasons ?? [])[0] ?? 'rejected'}` : ''}
</span>
