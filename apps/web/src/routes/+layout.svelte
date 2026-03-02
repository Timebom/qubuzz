<script lang="ts">
	import '../app.css';
	import ThemeButton from '$lib/components/ThemeButton.svelte';
	import UserTerminal from '$lib/components/UserTerminal.svelte';
	import RetroButton from '$lib/components/RetroButton.svelte';
	let { children } = $props();
	let isTerminalOpen = $state(false);
</script>

<RetroButton
	onclick={() => {
		isTerminalOpen = true;
	}}
	cls="fixed top-5 right-5 z-50 px-4 py-2">User Terminal</RetroButton
>

<div class="mx-auto max-w-6xl p-8">
	{@render children()}
</div>

<UserTerminal isOpen={isTerminalOpen} onclose={() => (isTerminalOpen = false)}
	><ThemeButton /></UserTerminal
>
