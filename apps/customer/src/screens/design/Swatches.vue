<script setup lang="ts">
import { label } from '@petpop/core';
import { PRow, Swatch } from '@petpop/ui-vue';
withDefaults(defineProps<{ value: string; options: { name: string; hex: string }[]; testId: string; size?: string; perRow?: number }>(), { size: '2.75rem' });
defineEmits<{ pick: [string] }>();
</script>

<template>
  <!-- in rows of perRow (the fur palette's rows of eight, decision 198); a phone, too narrow for eight touch targets,
       halves each row, so a family still starts its own line -->
  <div v-if="perRow" class="rows grid w-full gap-2 pb-1" :style="{ '--per-row': perRow, '--half-row': Math.ceil(perRow / 2), '--swatch': size }">
    <Swatch v-for="o in options" :key="o.name" :hex="o.hex" :label="label(o.name)" :size="size" fit :selected="o.hex.toUpperCase() === value.toUpperCase()"
      :test-id="`${testId}-${o.name}`" @click="$emit('pick', o.hex.toUpperCase())" />
  </div>
  <PRow v-else>
    <Swatch v-for="o in options" :key="o.name" :hex="o.hex" :label="label(o.name)" :size="size" :selected="o.hex.toUpperCase() === value.toUpperCase()"
      :test-id="`${testId}-${o.name}`" @click="$emit('pick', o.hex.toUpperCase())" />
  </PRow>
</template>

<style scoped>
.rows { grid-template-columns: repeat(var(--per-row), minmax(0, var(--swatch))); }
@media (max-width: 479px) { .rows { grid-template-columns: repeat(var(--half-row), minmax(0, var(--swatch))); } }
</style>
