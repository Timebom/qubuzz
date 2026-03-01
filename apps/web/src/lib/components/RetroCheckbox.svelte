<script lang="ts">
	type RetroColor = 'blue' | 'green' | 'red' | 'yellow';

	interface Props {
		label?: string;
		checked: boolean;
		color?: RetroColor;
	}

	let {
		label = "",
		checked = $bindable(),
		color = 'green'
	}: Props = $props();

	const themes = {
		blue: 'var(--accent-blue)',
		green: 'var(--accent-green)',
		red: 'var(--accent-red)',
		yellow: 'var(--accent-yellow)'
	};
</script>

<label class="retro-check-label group">
	<div class="checkbox-box">
		<input
			type="checkbox"
			bind:checked={checked}
			class="sr-only"
		/>

		<div
			class="visual"
			class:checked={checked}
			style:--bg-color={themes[color]}
		>
			{#if checked}
				<svg viewBox="0 0 24 24" class="icon">
					<path d="M20 6L9 17l-5-5" fill="none" stroke="white" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>
				</svg>
			{/if}
		</div>
	</div>

	{#if label}
		<span class="label-text">{label}</span>
	{/if}
</label>

<style>
	.retro-check-label {
		display: inline-flex;
		align-items: center;
		gap: 8px;
		cursor: pointer;
		user-select: none;
		padding: 2px;
	}

	.checkbox-box {
		position: relative;
		width: 18px; /* Small footprint */
		height: 18px;
	}

	/* Completely hides the browser default to prevent artifacts */
	.sr-only {
		position: absolute;
		width: 1px;
		height: 1px;
		padding: 0;
		margin: -1px;
		overflow: hidden;
		clip: rect(0, 0, 0, 0);
		white-space: nowrap;
		border-width: 0;
	}

	.visual {
		width: 100%;
		height: 100%;
		background: var(--input-bg);
		border: 2px solid var(--border-color);
		border-radius: 3px;
		transition: all 0.1s ease;
		display: flex;
		align-items: center;
		justify-content: center;
	}

	.visual.checked {
		background-color: var(--bg-color);
		border-color: var(--text-primary);
	}

	.icon {
		width: 12px;
		height: 12px;
	}

	.label-text {
		font-family: 'Courier New', monospace;
		font-size: 12px;
		font-weight: bold;
		text-transform: uppercase;
		color: var(--text-primary);
	}

	/* Subtle hover effect for the box */
	.retro-check-label:hover .visual {
		border-color: var(--text-muted);
		transform: scale(1.05);
	}
</style>
