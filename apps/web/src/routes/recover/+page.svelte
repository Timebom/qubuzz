<script lang="ts">
	import Container from '$lib/components/Container.svelte';
	import RetroCard from '$lib/components/RetroCard.svelte';
	import RetroButton from '$lib/components/RetroButton.svelte';
	import RetroInput from '$lib/components/RetroInput.svelte';
	import RetroDialog from '$lib/components/RetroDialog.svelte';
	import { authStore } from '$lib/stores/auth.svelte';

	// Tab Management
	let activeTab = $state<'password' | 'username'>('password');

	// Form State
	let email = $state('');
	let password = $state('');
	let newPassword = $state('');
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

	async function handlePasswordReset() {
		if (newPassword !== confirmPassword) {
			showDialog('SYNC_ERROR', 'PASSWORDS DO NOT MATCH.', 'alert');
			return;
		}
		try {
			const res = await authStore.forgotPassword(email, newPassword);
			showDialog('PROTOCOL_EXECUTED', res.message, res.success ? 'success' : 'alert');
		} catch (e: any) {
			showDialog('FATAL_ERROR', e.message, 'error');
		}
	}

	async function handleUsernameRecovery() {
		try {
			const res = await authStore.forgotUsername(email, password);
			if (res.username) {
				showDialog('ID_RECOVERED', `FOUND USERNAME: ${res.username}`, 'success');
			} else {
				showDialog('ID_NOT_FOUND', res.message, 'alert');
			}
		} catch (e: any) {
			showDialog('FATAL_ERROR', e.message, 'error');
		}
	}
</script>

<Container>
	<div class="flex min-h-[70vh] items-center justify-center">
		<div class="retro-card w-full max-w-md">
			<div class="tab-header -mb-0.5 flex flex-row gap-1 px-2">
				<RetroButton type="yellow" onclick={() => (activeTab = 'password')} cls="w-full"
					>RECOVER_PASS</RetroButton
				>
				<RetroButton type="blue" onclick={() => (activeTab = 'username')} cls="w-full"
					>RECOVER_ID</RetroButton
				>
			</div>
			<div class="mt-2">
				<RetroCard title="">
					{#if activeTab === 'password'}
						<form
							onsubmit={(e) => {
								e.preventDefault();
								handlePasswordReset();
							}}
							class="space-y-4"
						>
							<p class="text-text-muted mt-4 mb-4 text-[16px] tracking-widest uppercase">
								Target Email for Reset Password:
							</p>
							<div>
								<label for="email" class="text-text-main mb-2 block font-bold">EMAIL</label>
								<RetroInput bind:value={email} placeholder="USER@SERI.COM" />
							</div>
							<div>
								<label for="newPass" class="text-text-main mb-2 block font-bold">NEW_PASSWORD</label
								>
								<RetroInput type="password" bind:value={newPassword} placeholder="********" />
							</div>
							<div>
								<label for="confPass" class="text-text-main mb-2 block font-bold"
									>CONFIRM_NEW_PASSWORD</label
								>
								<RetroInput type="password" bind:value={confirmPassword} placeholder="********" />
							</div>
							<div class="flex flex-col gap-3 pt-4">
								<RetroButton
									type="yellow"
									onclick={handlePasswordReset}
									disabled={authStore.loading}
								>
									{authStore.loading ? 'REWRITING_MEMORY...' : 'UPDATE_CREDENTIALS'}
								</RetroButton>
							</div>
						</form>
					{:else if activeTab === 'username'}
						<form
							onsubmit={(e) => {
								e.preventDefault();
								handleUsernameRecovery();
							}}
							class="space-y-4"
						>
							<p class="text-text-muted mt-4 mb-4 text-[16px] tracking-widest uppercase">
								Verify Identity to reveal ID:
							</p>
							<div>
								<label for="email" class="text-text-main mb-2 block font-bold">EMAIL</label>
								<RetroInput bind:value={email} placeholder="USER@SERI.COM" />
							</div>
							<div>
								<label for="pass" class="text-text-main mb-2 block font-bold">PASSWORD</label>
								<RetroInput type="password" bind:value={password} placeholder="********" />
							</div>
							<div class="flex flex-col gap-3 pt-4">
								<RetroButton
									type="blue"
									onclick={handleUsernameRecovery}
									disabled={authStore.loading}
								>
									{authStore.loading ? 'SCANNING_DATABASE...' : 'RETRIEVE_USERNAME'}
								</RetroButton>
							</div>
						</form>
					{/if}
					<div class="border-retro-border mt-8 border-t-2 border-dashed pt-4 text-center">
						<p class="text-text-sub text-sm">
							NOW LOGIN? <a href="/login" class="text-retro-green hover:underline">BACK_TO_LOGIN</a>
						</p>
					</div>
				</RetroCard>
			</div>
		</div>
	</div>
</Container>

<RetroDialog
	isOpen={dialogOpen}
	title={dialogTitle}
	type={dialogType}
	onclose={() => (dialogOpen = false)}
>
	<p>{dialogMessage}</p>
</RetroDialog>

<style>
	.tab-header {
		position: relative;
		z-index: 10;
	}
</style>
