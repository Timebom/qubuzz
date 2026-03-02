<script lang="ts">
	import Container from '$lib/components/Container.svelte';
	import RetroCard from '$lib/components/RetroCard.svelte';
	import RetroButton from '$lib/components/RetroButton.svelte';
	import RetroInput from '$lib/components/RetroInput.svelte';
	import RetroDialog from '$lib/components/RetroDialog.svelte';
	import { authStore } from '$lib/stores/auth.svelte';
	import { goto } from '$app/navigation';

	// Form State
	let username = $state('');
	let email = $state('');
	let password = $state('');
	let confirmPassword = $state('');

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

	async function handleSignup() {
		// Basic Validation
		if (password !== confirmPassword) {
			showDialog('VALIDATION_ERROR', 'PASSWORDS DO NOT MATCH. PLEASE VERIFY STRINGS.', 'alert');
			return;
		}
		if (!username || !email || !password) {
			showDialog('INPUT_REQUIRED', 'ALL FIELDS MUST BE POPULATED BEFORE UPLOAD.', 'alert');
			return;
		}

		try {
			await authStore.register(username, email, password);
			// Success feedback
			showDialog('REGISTRATION_SUCCESS', 'ACCOUNT CREATED. PROCEEDING TO TERMINAL...', 'success');
			// Optional: delay redirect so they see the success message
			setTimeout(() => {
				dialogOpen = false;
				goto('/login');
			}, 2000);
		} catch (e: any) {
			showDialog('SYSTEM_FAILURE', e.message || 'UNKNOWN ERROR DURING REGISTRATION', 'error');
		}
	}
</script>

<Container>
	<div class="flex min-h-[70vh] items-center justify-center">
		<div class="retro-card w-full max-w-md">
			<RetroCard title="CREATE NEW ACCOUNT">
				<form
					onsubmit={(e) => {
						e.preventDefault();
						handleSignup();
					}}
					class="space-y-4"
				>
					<div>
						<label for="username" class="text-text-main mb-2 block font-bold">USERNAME</label>
						<RetroInput bind:value={username} placeholder="username..." />
					</div>
					<div>
						<label for="email" class="text-text-main mb-2 block font-bold">EMAIL</label>
						<RetroInput bind:value={email} placeholder="USER@SERI.COM" />
					</div>
					<div>
						<label for="password" class="text-text-main mb-2 block font-bold">PASSWORD</label>
						<RetroInput type="password" bind:value={password} placeholder="********" />
					</div>
					<div>
						<label for="confirm" class="text-text-main mb-2 block font-bold">CONFIRM PASSWORD</label
						>
						<RetroInput type="password" bind:value={confirmPassword} placeholder="********" />
					</div>
					<div class="flex flex-col gap-3 pt-4">
						<RetroButton type="green" onclick={handleSignup} disabled={authStore.loading}>
							{#if authStore.loading}
								UPLOADING_DATA...
							{:else}
								CONFIRM & START
							{/if}
						</RetroButton>
					</div>
				</form>
				<div class="border-retro-border mt-8 border-t-2 border-dashed pt-4 text-center">
					<p class="text-text-sub text-sm">
						ALREADY HAVE A SESSION? <a href="/login" class="text-retro-blue hover:underline"
							>LOGIN_HERE</a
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
	<!-- class="text-text-main font-mono text-sm leading-relaxed" -->
	<p>
		{dialogMessage}
	</p>
</RetroDialog>
