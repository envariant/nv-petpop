<script setup lang="ts">
// Breed search and grid: the on-screen keyboard on a kiosk, the system keyboard otherwise. Each breed shows its
// thumbnail from the active release, or a silhouette when it has none. Every tile is the same: the
// picture in a box of fixed height, the breed's short name under it in at most two lines.
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue';
import { KioskApi } from '@petpop/core';
import type { Breed } from '@petpop/core';
import { Keyboard, PTitle, TextDisplay, Tile, isKiosk } from '@petpop/ui-vue';
import { useSession } from '../stores/session';
const s = useSession();
const q = ref('');
const items = ref<Breed[]>([]);
const typing = ref(false);
let t = 0;
let seq = 0;
watch([() => s.species, q], () => {
  clearTimeout(t);
  const mine = ++seq;
  t = window.setTimeout(() => {
    KioskApi.breeds(s.species ?? 'dog', q.value).then((r) => mine === seq && (items.value = r.items)).catch(() => undefined);
  }, 120);
}, { immediate: true });
onBeforeUnmount(() => clearTimeout(t));
const silhouette = computed(() => (s.species === 'cat' ? '🐈' : '🐕'));
const broken = reactive(new Set<string>());   // a thumbnail that fails to load shows the silhouette
</script>

<template>
  <div class="flex h-full flex-col px-4 pb-4 pt-2 md:px-8">
    <PTitle sub="Search or tap. Not sure? Pick Mixed.">Which breed?</PTitle>
    <button v-if="isKiosk" class="mb-3 text-left" data-testid="breed-search" @click="typing = true">
      <TextDisplay :value="q" placeholder="🔍  Search breeds" />
    </button>
    <input v-else v-model="q" data-testid="breed-search-input" type="search" placeholder="🔍  Search breeds" autocomplete="off"
      class="mb-3 rounded-tile border-4 border-line bg-card px-4 py-3 text-lg text-ink outline-none focus:border-accent md:text-xl" />
    <div class="no-scrollbar min-h-0 flex-1 overflow-y-auto pb-4">
    <div class="grid grid-cols-[repeat(auto-fill,minmax(8.5rem,1fr))] gap-3" data-testid="breed-grid">
      <Tile v-for="b in items" :key="b.id" :label="b.short_label" :full-label="b.label" :lines="2" :test-id="`breed-${b.id}`"
        :dashed="b.id === 'mixed'" @click="s.chooseBreed(b)">
        <span class="flex h-[5.5rem] w-full shrink-0 items-center justify-center" aria-hidden="true">
          <img v-if="b.thumbnail_url && !broken.has(b.id)" :src="b.thumbnail_url" alt="" draggable="false" loading="lazy"
            class="h-full w-[5.5rem] object-contain" :data-testid="`breed-thumb-${b.id}`" @error="broken.add(b.id)" />
          <span v-else class="text-4xl">{{ b.id === 'mixed' ? '❓' : silhouette }}</span>
        </span>
      </Tile>
      <p v-if="items.length === 0" class="col-span-full text-lg text-muted">No breed matches “{{ q }}”. Try Mixed / not sure.</p>
    </div>
    </div>
    <Keyboard v-if="isKiosk && typing" v-model="q" :max-length="30" compact :capitalize="false" @done="typing = false" />
  </div>
</template>
