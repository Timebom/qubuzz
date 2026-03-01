<script lang="ts">
	interface Props {
		isOpen: boolean;
		onclose: () => void;
		title?: string;
		children: any;
	}

	let { isOpen, onclose, title = "SYSTEM SETTINGS", children }: Props = $props();

	// Handler to allow closing the menu with keyboard (Enter or Space)
	function handleKeydown(event: KeyboardEvent) {
		if (event.key === 'Enter' || event.key === ' ') {
			onclose();
		}
		// Also allow closing with Escape key
		if (event.key === 'Escape') {
			onclose();
		}
	}
</script>

{#if isOpen}
	<div
		class="menu-overlay"
		onclick={onclose}
		onkeydown={handleKeydown}
		role="button"
		tabindex="0"
		aria-label="Close menu"
	>
		<div
			class="menu-window"
			onclick={(e) => e.stopPropagation()}
			onkeydown={(e) => e.stopPropagation()}
			role="none"
		>
			<div class="menu-header">
				<h2 class="text-sm font-bold tracking-widest uppercase">{title}</h2>
				<button class="close-x" onclick={onclose} aria-label="Close">×</button>
			</div>

			<div class="menu-content custom-scrollbar">
				{@render children()}
			</div>

			<div class="menu-footer">
				<span class="animate-pulse text-xs text-accent-green text-text-muted">● SYSTEM_READY</span>
				<button class="retro-btn py-1 px-4 text-xs font-bold text-text-muted" onclick={onclose}>EXIT_MENU</button>
			</div>
		</div>
	</div>
{/if}

<style>
	.menu-overlay {
		position: fixed;
		inset: 0;
		background: rgba(0, 0, 0, 0.75);
		backdrop-filter: blur(4px);
		display: flex;
		align-items: center;
		justify-content: center;
		z-index: 100;
		outline: none; /* Hide focus ring on overlay background */
	}

	.menu-window {
		width: 90vw;
		max-width: 450px;
		max-height: 80vh;
		background: var(--bg-primary);
		border: 3px solid var(--border-color);
		border-radius: 12px;
		box-shadow: 10px 10px 0 var(--shadow-color);
		display: flex;
		flex-direction: column;
		overflow: hidden;
		cursor: default; /* Ensure cursor doesn't look like a button inside the menu */
	}

	.menu-header {
		padding: 1rem 1.25rem;
		background: var(--bg-secondary);
		border-bottom: 2px dashed var(--border-color);
		display: flex;
		justify-content: space-between;
		align-items: center;
	}

	.menu-content {
		padding: 1.25rem;
		overflow-y: auto;
		flex-grow: 1;
	}

	.menu-footer {
		padding: 0.75rem 1.25rem;
		background: var(--bg-tertiary);
		border-top: 1px solid var(--border-color);
		display: flex;
		justify-content: space-between;
		align-items: center;
	}

	.close-x {
		font-size: 1.5rem;
		line-height: 1;
		cursor: pointer;
		color: var(--text-muted);
		background: none;
		border: none;
	}

	.close-x:hover { color: var(--accent-red); }

	/* Custom Retro Scrollbar */
	.custom-scrollbar::-webkit-scrollbar { width: 8px; }
	.custom-scrollbar::-webkit-scrollbar-track { background: var(--bg-secondary); }
	.custom-scrollbar::-webkit-scrollbar-thumb {
		background: var(--border-color);
		border-radius: 4px;
	}

	/* Prevent clicking inside from selecting text */
	.menu-window { user-select: none; }
</style>
