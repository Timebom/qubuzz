<script lang="ts">
	import Container from '$lib/components/Container.svelte';
	import ConsoleScreen from '$lib/components/ConsoleScreen.svelte';
	import HistoryPanel from '$lib/components/HistoryPanel.svelte';
	import RetroButton from '$lib/components/RetroButton.svelte';
	import { goto } from '$app/navigation';
	import { onMount } from 'svelte';
	import { authStore } from '$lib/stores/auth.svelte';

	// Fetch history on page load if the user is authenticated
	onMount(() => {
		if (authStore.isAuthenticated) {
			authStore.getHistory(50); // Fetch up to 50 recent items
		} else {
			// Redirect guests back to login
			goto('/login');
		}
	});

	function handleLogout() {
		authStore.logout();
		goto('/');
	}
</script>

<RetroButton
	onclick={() => {
		goto('/');
	}}
	cls="fixed top-5 left-5 z-50 px-4 py-2">Home</RetroButton
>
<Container>
	<div class="space-y-10 py-8">
		<section>
			<h2 class="section-label">SYSTEM_USER_PROFILE</h2>
			<ConsoleScreen>
				<div class="flex flex-col justify-between gap-6 md:flex-row md:items-center">
					<div class="space-y-1">
						<h1 class="text-accent-green text-3xl font-bold tracking-tighter uppercase">
							{authStore.user?.username || 'UNKNOWN_SUBJECT'}
						</h1>
						<div class="text-text-muted flex flex-col font-mono text-xs">
							<span>EMAIL: {authStore.user?.email || 'N/A'}</span>
							<span>UID: {authStore.user?.id.toString().padStart(5, '0') || '00000'}</span>
							<span>STATUS: <span class="text-accent-green">ACTIVE_NODE</span></span>
						</div>
					</div>

					<div class="flex gap-3">
						<RetroButton type="yellow" onclick={() => goto('/recover')}>EDIT_KEYS</RetroButton>
						<RetroButton type="red" onclick={handleLogout}>LOGOUT</RetroButton>
					</div>
				</div>
			</ConsoleScreen>
		</section>

		<section>
			<div class="mb-4 flex items-center justify-between">
				<h3 class="section-label m-0">DATABASE_ACCESS_HISTORY</h3>
				<span class="text-text-muted font-mono text-[12px]">
					LAST_SYNC: {new Date().toLocaleTimeString()}
				</span>
			</div>

			<HistoryPanel />
		</section>

		<section class="flex flex-col gap-4 md:grid-cols-3">
			<div class="stat-card">
				<span class="stat-label">TOTAL_QUERIES</span>
				<span class="stat-value">{authStore.history.length}</span>
			</div>
		</section>
	</div>
</Container>

<style>
	.section-label {
		font-size: 14px;
		font-weight: 800;
		color: var(--accent-yellow);
		margin-bottom: 1rem;
		letter-spacing: 2px;
		display: block;
		border-left: 4px solid var(--accent-yellow);
		padding-left: 12px;
		text-transform: uppercase;
	}

	.stat-card {
		background: var(--bg-secondary);
		border: 2px solid var(--border-color);
		padding: 1rem;
		border-radius: 8px;
		display: flex;
		flex-direction: column;
		align-items: center;
		font-family: 'JetBrains Mono', monospace;
	}

	.stat-label {
		font-size: 12px;
		color: var(--text-muted);
		margin-bottom: 4px;
	}

	.stat-value {
		font-size: 1.5rem;
		font-weight: bold;
		color: var(--accent-green);
	}
</style>
