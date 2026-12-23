<script setup lang="ts">
import { computed } from 'vue';
import { cx } from './mode';
// `lines` fixes the name to that many lines (clamped) under a picture box of fixed height, so every tile of a grid
// has its picture and its name at the same place whatever the name's length; `fullLabel` is what a screen reader
// hears and a pointer's tooltip shows when the shown label is a short form of it.
const props = defineProps<{ label: string; fullLabel?: string; lines?: number; selected?: boolean; highlight?: boolean; testId?: string; dashed?: boolean }>();
defineEmits<{ click: [] }>();
const nameStyle = computed(() => (props.lines ? {
  // the line height is set here, not by the text size's class (md:text-lg brings its own), so the box is lines high
  display: '-webkit-box', WebkitBoxOrient: 'vertical' as const, WebkitLineClamp: props.lines, overflow: 'hidden',
  lineHeight: 1.25, height: `${props.lines * 1.25}em`, flexShrink: 0, overflowWrap: 'anywhere' as const,
} : undefined));
</script>

<template>
  <button
    :aria-pressed="selected"
    :aria-label="fullLabel ?? label"
    :title="fullLabel && fullLabel !== label ? fullLabel : undefined"
    :data-testid="testId"
    :class="cx(
      'press hit flex min-h-[6rem] flex-col items-center gap-1 rounded-tile border-4 bg-card p-2 shadow-soft transition-colors',
      lines ? 'justify-start' : 'justify-center',
      selected ? 'border-accent' : dashed ? 'border-dashed border-line' : 'border-transparent',
      highlight && 'ring-highlight',
    )"
    @click="$emit('click')"
  >
    <slot />
    <span class="font-display text-base font-medium leading-tight md:text-lg" :class="lines ? 'w-full text-center' : undefined" :style="nameStyle"
      :data-testid="testId && lines ? `${testId}-name` : undefined">{{ label }}</span>
  </button>
</template>
