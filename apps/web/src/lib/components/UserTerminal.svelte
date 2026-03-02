<script lang="ts">
	import RetroMenu from './RetroMenu.svelte';
	import ConsoleScreen from './ConsoleScreen.svelte';
	import RetroButton from './RetroButton.svelte';
	import { authStore } from '$lib/stores/auth.svelte';
	import { theme } from '$lib/stores/theme.svelte';
	import { goto } from '$app/navigation';

	interface Props {
		isOpen: boolean;
		onclose: () => void;
		children: any;
	}

	let { isOpen, onclose, children }: Props = $props();

	function navigateTo(path: string) {
		onclose();
		goto(path);
	}

	async function handleLogout() {
		authStore.logout();
		onclose();
		goto('/');
	}
</script>

<RetroMenu {isOpen} {onclose} title="USER_DATABASE_ACCESS">
	<div class="space-y-8">
		<section>
			<h3 class="section-label">IDENTITY</h3>
			<ConsoleScreen>
				<div class="flex flex-col gap-1 font-mono">
					{#if authStore.isAuthenticated}
						<span class="text-text-muted text-xl font-bold tracking-tighter">
							{authStore.user?.username.toUpperCase()}
						</span>
						<span class="text-text-muted text-xs uppercase"> ACCESS_LEVEL: GENERAL </span>
						<span class="text-text-muted text-[14px] italic">
							{authStore.user?.email}
						</span>
					{:else}
						<span class="text-text-muted text-xl font-bold tracking-tighter"> GUEST_NODE </span>
						<span class="text-text-muted text-xs uppercase"> STATUS: UNAUTHORIZED_ACCESS </span>
					{/if}
				</div>
			</ConsoleScreen>
		</section>

		<section class="flex flex-col space-y-2">
			<h3 class="section-label">SYSTEM_CONFIG</h3>
			{@render children()}
			<!-- <RetroSettingTile
				label="TURBO_COMPUTE"
				description="Higher CPU priority for math engine"
				bind:checked={highPerformance}
				color="red"
			/> -->
		</section>

		<section class="border-retro-border border-t-2 border-dashed pt-4">
			<h3 class="section-label">SESSION_CONTROL</h3>
			<div class="flex flex-col gap-3">
				{#if authStore.isAuthenticated}
					<RetroButton type="yellow" onclick={() => navigateTo('/recover')}>
						RECOVER_ACCESS_KEY
					</RetroButton>
					<RetroButton type="red" onclick={handleLogout}>TERMINATE_SESSION (LOGOUT)</RetroButton>
				{:else}
					<div class="grid-col grid gap-2">
						<RetroButton type="blue" onclick={() => navigateTo('/login')}>
							LOAD_SAVE (LOGIN)
						</RetroButton>
						<RetroButton type="green" onclick={() => navigateTo('/signup')}>
							NEW_PLAYER (SIGNUP)
						</RetroButton>
					</div>
				{/if}
			</div>
		</section>
	</div>
</RetroMenu>

<style>
	.section-label {
		font-size: 11px;
		font-weight: 800;
		color: var(--accent-yellow);
		margin-bottom: 0.75rem;
		letter-spacing: 2px;
		display: block;
		border-left: 4px solid var(--accent-yellow);
		padding-left: 8px;
	}
</style>
