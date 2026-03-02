<script lang="ts">
	import Container from '$lib/components/Container.svelte';
	import RetroCard from '$lib/components/RetroCard.svelte';
	import RetroButton from '$lib/components/RetroButton.svelte';
	import RetroInput from '$lib/components/RetroInput.svelte';
	import RetroDialog from '$lib/components/RetroDialog.svelte';
	import RetroCheckbox from '$lib/components/RetroCheckbox.svelte';
	import { goto } from '$app/navigation';
	import { authStore } from '$lib/stores/auth.svelte';

	// Form State
	let username = $state('');
	let password = $state('');
	let rememberMe = $state(false);

	// Dialog State
	let dialogOpen = $state(false);
	let dialogTitle = $state('');
	let dialogMessage = $state('');
	let dialogType = $state<'info' | 'alert' | 'error' | 'success'>('info');

	function showDialog(title: string, message: string, type: typeof dialogType = 'info') {
		dialogTitle = title;
		dialogMessage = message;
		dialogType = type;
		dialogOpen = true;
	}

	async function handleLogin() {
		if (!username || !password) {
			showDialog('CREDENTIALS_MISSING', 'PLEASE ENTER BOTH USERNAME AND ACCESS KEY.', 'alert');
			return;
		}

		try {
			await authStore.login(username, password, rememberMe);
			showDialog(
				'AUTH_GRANTED',
				`WELCOME BACK, ${username.toUpperCase()}. INITIALIZING SESSION...`,
				'success'
			);

			// Redirect after a short delay to show the success dialog
			setTimeout(() => {
				dialogOpen = false;
				goto('/'); // Or your desired dashboard route
			}, 1500);
		} catch (e: any) {
			showDialog('AUTH_DENIED', e.message || 'INVALID USERNAME OR PASSWORD.', 'error');
		}
	}

	function handle_recover() {
		setTimeout(() => {
			goto('/recover');
		}, 300);
	}
</script>

<!-- onsubmit={(e) => {
						e.preventDefault;
						handleLogin();
					}} -->
<Container>
	<div class="flex min-h-[70vh] items-center justify-center">
		<div class="retro-card w-full max-w-md">
			<RetroCard title="SERI LOGIN">
				<form class="space-y-4">
					<div>
						<label for="username" class="text-text-main mb-2 block font-bold"
							>LOGIN ID (USERNAME)</label
						>
						<RetroInput bind:value={username} placeholder="ENTER USERNAME..." />
					</div>
					<div>
						<label for="password" class="text-text-main mb-2 block font-bold">PASSWORD</label>
						<RetroInput type="password" bind:value={password} placeholder="ENTER PASSWORD..." />
					</div>
					<div class="flex items-center gap-2 py-2">
						<RetroCheckbox bind:checked={rememberMe} color="yellow" />
						<label for="remember" class="text-text-muted text-xm font-bold"
							>PERSIST SESSION (REMEMBER ME)</label
						>
					</div>

					<div class="flex flex-col gap-3 pt-4">
						<RetroButton type="blue" onclick={handleLogin} disabled={authStore.loading}
							>{#if authStore.loading}
								VERIFYING_IDENTITY...
							{:else}
								LOAD SESSION (LOGIN)
							{/if}
						</RetroButton>
						<RetroButton type="yellow" onclick={handle_recover}>RECOVER LOGIN</RetroButton>
					</div>
				</form>
				<div class="border-retro-border mt-8 border-t-2 border-dashed pt-4 text-center">
					<p class="text-text-sub text-sm">
						NEW USER? <a href="/signup" class="text-retro-green hover:underline"
							>CREATE_NEW_ACCOUNT</a
						>
					</p>
				</div>
			</RetroCard>
		</div>
	</div>
</Container>

<RetroDialog
	isOpen={dialogOpen}
	title={dialogTitle}
	type={dialogType}
	onclose={() => (dialogOpen = false)}
>
	<div class="space-y-2">
		<p class="text-text-main font-mono text-sm leading-relaxed">
			{dialogMessage}
		</p>
		{#if dialogType === 'success'}
			<div class="mt-4 h-1 w-full overflow-hidden bg-gray-800">
				<div class="bg-retro-green h-full animate-[progress_1.5s_linear]"></div>
			</div>
		{/if}
	</div>
</RetroDialog>

<style>
	@keyframes progress {
		from {
			width: 0%;
		}
		to {
			width: 100%;
		}
	}
</style>
