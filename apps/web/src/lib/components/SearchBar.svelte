<script lang="ts">
	// Import the specific MouseEventHandler type from svelte
	import type { KeyboardEventHandler, MouseEventHandler } from 'svelte/elements';
	interface Props {
		value: string;
		placeholder?: string;
		onMenuClick?: MouseEventHandler<HTMLButtonElement>;
		onSearchClick?: MouseEventHandler<HTMLButtonElement>;
		onkeydown?: KeyboardEventHandler<HTMLInputElement>;
	}

	let {
		value = $bindable(),
		placeholder = 'SEARCH DATABASE...',
		onMenuClick = () => {
			console.log('Button pressed!');
		},
		onSearchClick = () => {
			console.log('Button pressed!');
		},
		onkeydown = () => {
			console.log('Input clicked!');
		}
	}: Props = $props();
</script>

<div class="retro-search-container">
	<button type="button" class="search-side-btn border-r-2" onclick={onMenuClick}>
		<span>≡</span>
	</button>

	<div class="input-wrapper">
		<input type="text" bind:value {placeholder} {onkeydown} class="retro-search-input" />
	</div>

	<button type="button" class="search-side-btn border-l-2" onclick={onSearchClick}>
		<span>🔍</span>
	</button>
</div>

<style>
	.retro-search-container {
		display: flex;
		align-items: stretch; /* Forces all children to have the same height */
		width: 100%;
		height: 56px; /* Fixed height for consistency */
		background: var(--input-bg); /* */
		border: 2px solid var(--border-color); /* */
		border-radius: 12px;
		overflow: hidden;
		box-shadow: 4px 4px 0 var(--shadow-color); /* */
		margin-bottom: 2rem;
	}

	/* Wrapper to handle the input's flex growth without breaking alignment */
	.input-wrapper {
		flex-grow: 1;
		display: flex;
		align-items: center;
	}

	.search-side-btn {
		display: flex;
		align-items: center;
		justify-content: center;
		width: 56px; /* Match the height for a perfect square */
		background: var(--bg-secondary); /* */
		color: var(--text-primary); /* */
		border-color: var(--border-color); /* */
		cursor: pointer;
		font-size: 1.25rem;
		transition: all 0.2s ease;
		padding: 0; /* Critical: Remove default button padding */
		border-top: none;
		border-bottom: none;
	}

	.search-side-btn:hover {
		background: var(--button-hover); /* */
	}

	.retro-search-input {
		width: 100%;
		height: 100%;
		padding: 0 1rem;
		background: transparent;
		border: none !important;
		outline: none !important;
		color: var(--text-primary); /* */
		font-family: 'Courier New', 'monospace'; /* */
		font-size: 1.1rem;
		line-height: normal; /* Critical: Prevent vertical offset */
	}

	/* Ensure the focus state stays inside the custom container */
	.retro-search-container:focus-within {
		border-color: var(--accent-blue); /* */
		box-shadow: 6px 6px 0 var(--shadow-color); /* */
	}
</style>
