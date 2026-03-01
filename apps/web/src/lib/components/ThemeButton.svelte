<script lang="ts">
	import { theme } from '$lib/stores/theme.svelte';
</script>

<button onclick={() => theme.toggle()} class="retro-btn fixed top-5 right-5 z-50 px-4 py-2">
	{theme.current === 'light' ? '🌙 Dark' : '☀️ Light'} Mode
</button>

<style>
	button {
		color: var(--text-secondary);
	}
</style>
