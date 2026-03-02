<script lang="ts">
	import { theme } from '$lib/stores/theme.svelte';
	import RetroButton from './RetroButton.svelte';
</script>

<!-- class="retro-btn fixed top-5 right-5 z-50 px-4 py-2" -->
<RetroButton type="yellow" onclick={() => theme.toggle()}>
	{theme.current === 'light' ? '🌙 Dark' : '☀️ Light'} Mode
</RetroButton>
