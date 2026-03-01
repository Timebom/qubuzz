<script lang="ts">
	export const prerender = true;
	export const trailingSlash = 'always';
	import '../app.css';
	import ThemeButton from '$lib/components/ThemeButton.svelte';
	let { children } = $props();
</script>

<ThemeButton />

<div class="mx-auto max-w-6xl p-8">
	{@render children()}
</div>
