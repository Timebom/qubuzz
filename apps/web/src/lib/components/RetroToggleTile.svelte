<script lang="ts">
	import RetroToggle from './RetroToggle.svelte';

	type RetroColor = 'blue' | 'green' | 'red' | 'yellow';

	interface Props {
		label: string;
		description?: string;
		checked: boolean;
		color?: RetroColor;
	}

	let { label, description = "", checked = $bindable(), color = 'blue' }: Props = $props();
</script>

<div class="toggle-tile" class:is-active={checked} style:--accent={color}>
	<div class="content">
		<span class="label">{label}</span>
		{#if description}
			<span class="description">{description}</span>
		{/if}
	</div>

	<div class="action">
		<RetroToggle bind:checked={checked} {color} />
	</div>
</div>

<style>
	.toggle-tile {
		display: flex;
		align-items: center;
		justify-content: space-between;
		padding: 0.7rem 1rem;
		background: var(--bg-primary);
		border: 1px solid rgba(255, 255, 255, 0.05);
		border-left: 3px solid var(--border-color);
		border-bottom: 1px solid rgba(0, 0, 0, 0.2);
		border-radius: 6px;
		margin-bottom: 0.5rem;
		transition: all 0.2s ease;
	}

	.toggle-tile.is-active {
		background: var(--bg-secondary);
		border-left-color: var(--accent-color);
	}

	.toggle-tile:hover {
		background: var(--bg-secondary);
		transform: translateX(2px);
	}

	.content {
		display: flex;
		flex-direction: column;
	}

	.label {
		font-family: 'Courier New', monospace;
		font-weight: bold;
		font-size: 0.8rem;
		color: var(--text-primary);
		text-transform: uppercase;
		letter-spacing: 0.5px;
	}

	.description {
		font-size: 9px;
		color: var(--text-muted);
		text-transform: uppercase;
		margin-top: 2px;
		opacity: 0.7;
	}

	/* Color logic matching RetroSettingTile */
	.toggle-tile[style*="--accent: blue"] { --accent-color: var(--accent-blue); }
	.toggle-tile[style*="--accent: green"] { --accent-color: var(--accent-green); }
	.toggle-tile[style*="--accent: red"] { --accent-color: var(--accent-red); }
	.toggle-tile[style*="--accent: yellow"] { --accent-color: var(--accent-yellow); }
</style>
