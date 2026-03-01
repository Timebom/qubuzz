<script lang="ts">
	interface Props {
		isOpen: boolean;
		title: string;
		type?: 'info' | 'alert' | 'error' | 'success';
		onclose: () => void;
		children: any;
	}

	let { isOpen, title, type = 'info', onclose, children }: Props = $props();
	let dialogRef: HTMLDialogElement;

	$effect(() => {
		if (isOpen) {
			dialogRef?.showModal();
			// Prevent scrolling the background when open
			document.body.style.overflow = 'hidden';
		} else {
			dialogRef?.close();
			document.body.style.overflow = 'auto';
		}
	});

	const typeColors = {
		info: 'border-retro-blue text-retro-blue',
		alert: 'border-retro-yellow text-retro-yellow',
		error: 'border-retro-red text-retro-red',
		success: 'border-retro-green text-retro-green'
	};
</script>

<dialog
	bind:this={dialogRef}
	{onclose}
	onclick={(e) => e.target === dialogRef && onclose()}
	class="retro-dialog-reset"
>
	<div class="retro-dialog-inner border-4 {typeColors[type]}">
		<div
			class="border-retro-border mb-4 flex items-center justify-between border-b-2 border-dashed pb-3"
		>
			<h3 class="text-text-main text-xl font-bold tracking-wider uppercase">{title}</h3>
			<button
				onclick={onclose}
				class="text-text-main cursor-pointer text-2xl leading-none hover:opacity-70">×</button
			>
		</div>

		<div class="text-text-sub mb-8 min-h-15 leading-relaxed">
			{@render children()}
		</div>

		<div class="flex justify-end">
			<button onclick={onclose} class="retro-btn px-8 py-2"> OK </button>
		</div>
	</div>
</dialog>

<style>
	/* Use :global to force override all browser defaults and artifacts */
	:global(.retro-dialog-reset) {
		/* Centering Logic */
		position: fixed;
		top: 50%;
		left: 50%;
		transform: translate(-50%, -50%);

		/* Resetting Artifacts */
		border: none !important;
		padding: 0 !important;
		background: transparent !important;
		outline: none !important;
		box-shadow: none !important;
		max-width: none;
		max-height: none;
		overflow: visible;
	}

	/* Fix for the white rim/outline that appears on focus */
	:global(.retro-dialog-reset:focus-visible) {
		outline: none !important;
	}

	/* Background overlay */
	:global(.retro-dialog-reset::backdrop) {
		background: rgba(15, 15, 15, 0.8) !important;
		backdrop-filter: blur(4px);
	}

	.retro-dialog-inner {
		background-color: var(--card-bg); /* Using your retro theme */
		border-radius: 12px;
		padding: 2rem;
		width: 90vw;
		max-width: 500px;
		box-shadow: 10px 10px 0 var(--shadow-color); /* Deep retro shadow */
		display: flex;
		flex-direction: column;
	}

	/* Svelte 5 friendly animation */
	:global(.retro-dialog-reset[open]) {
		animation: retro-appear 0.2s ease-out;
	}

	@keyframes retro-appear {
		from {
			opacity: 0;
			transform: translate(-50%, -48%) scale(0.98);
		}
		to {
			opacity: 1;
			transform: translate(-50%, -50%) scale(1);
		}
	}
</style>
