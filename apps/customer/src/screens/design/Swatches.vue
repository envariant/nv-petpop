<script setup lang="ts">
import { label } from '@petpop/core';
import { PRow, Swatch } from '@petpop/ui-vue';
import { computed } from 'vue';
const props = withDefaults(defineProps<{ value: string; options: { name: string; hex: string }[]; testId: string; size?: string; perRow?: number }>(), { size: '2.75rem' });
defineEmits<{ pick: [string] }>();
// in rows of perRow (the fur palette's rows of eight, decision 198), each swatch shrinking to fit a narrow panel
const cell = computed(() => props.perRow ? `min(${props.size}, calc((100cqw - ${props.perRow - 1} * 0.5rem) / ${props.perRow}))` : props.size);
</script>

<template>
  <div v-if="perRow" class="grid gap-2 pb-1" :style="{ containerType: 'inline-size', gridTemplateColumns: `repeat(${perRow}, max-content)` }">
    <Swatch v-for="o in options" :key="o.name" :hex="o.hex" :label="label(o.name)" :size="cell" :selected="o.hex.toUpperCase() === value.toUpperCase()"
      :test-id="`${testId}-${o.name}`" @click="$emit('pick', o.hex.toUpperCase())" />
  </div>
  <PRow v-else>
    <Swatch v-for="o in options" :key="o.name" :hex="o.hex" :label="label(o.name)" :size="size" :selected="o.hex.toUpperCase() === value.toUpperCase()"
      :test-id="`${testId}-${o.name}`" @click="$emit('pick', o.hex.toUpperCase())" />
  </PRow>
</template>
