// Every Studio screen by name (App.svelte and the stories render from this map).
import type { Component } from 'svelte';
import type { Screen } from './stores/session.svelte';
import Generate from './screens/Generate.svelte';
import Review from './screens/Review.svelte';
import Library from './screens/Library.svelte';
import Releases from './screens/Releases.svelte';
import Manual from './screens/Manual.svelte';
import Parts from './screens/Parts.svelte';
import Rigging from './screens/Rigging.svelte';
import Species from './screens/Species.svelte';
import Breed from './screens/Breed.svelte';
import Build from './screens/Build.svelte';
import Brief from './screens/Brief.svelte';
import NameScreen from './screens/Name.svelte';
import Generating from './screens/Generating.svelte';
import Result from './screens/Result.svelte';

export const SCREENS: Record<Screen, Component> = {
  generate: Generate, review: Review, library: Library, releases: Releases, manual: Manual, parts: Parts, rigging: Rigging,
  species: Species, breed: Breed, build: Build, brief: Brief, name: NameScreen, generating: Generating, result: Result,
};
