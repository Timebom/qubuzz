<script lang="ts">
	import RetroCheckbox from './RetroCheckbox.svelte';

	type RetroColor = 'blue' | 'green' | 'red' | 'yellow';

	interface Props {
		label: string;
		description?: string;
		checked: boolean;
		color?: RetroColor;
	}

	let {
		label,
		description = "",
		checked = $bindable(),
		color = 'blue'
	}: Props = $props();
</script>

<div class="setting-tile" class:is-active={checked} style:--accent={color}>
	<div class="info-group">
		<span class="label-text">{label}</span>
		{#if description}
			<span class="desc-text">{description}</span>
		{/if}
	</div>

	<div class="control-group">
		<RetroCheckbox bind:checked={checked} {color} />
	</div>
</div>

<style>
	.setting-tile {
		display: flex;
		align-items: center;
		justify-content: space-between;
		padding: 0.8rem 1rem; /* Reduced from 1rem to 0.6rem for a slimmer profile */
		background: var(--bg-primary);
		border-left: 3px solid var(--border-color); /* Thinner border */
		border-radius: 6px;
		margin-bottom: 0.5rem; /* Tighter spacing between tiles */
		transition: all 0.15s ease-out;
		border-top: 1px solid rgba(255, 255, 255, 0.03);
		border-right: 1px solid rgba(255, 255, 255, 0.03);
		border-bottom: 1px solid rgba(0, 0, 0, 0.2);
	}

	.setting-tile.is-active {
		background: var(--bg-secondary);
		border-left-color: var(--accent-color);
		/* Subtle inner glow matching the color */
		box-shadow: inset 4px 0 10px -4px rgba(var(--accent-rgb), 0.3);
	}

	.setting-tile:hover {
		background: var(--bg-secondary);
		transform: translateX(2px); /* Smaller movement for a tighter feel */
	}

	.info-group {
		display: flex;
		flex-direction: column;
		line-height: 1.2;
	}

	.label-text {
		font-family: 'Courier New', monospace;
		font-weight: bold;
		font-size: 0.8rem; /* Scaled down from 0.9rem */
		color: var(--text-primary);
		text-transform: uppercase;
		letter-spacing: 0.2px;
	}

	.desc-text {
		font-size: 10px; /* Scaled down from 10px */
		color: var(--text-muted);
		text-transform: uppercase;
		opacity: 0.7;
		margin-top: 2px;
	}

	.control-group {
		display: flex;
		align-items: center;
		height: 100%;
	}

	/* Color definitions for the border and logic */
	.setting-tile[style*="--accent: blue"] { --accent-color: var(--accent-blue); --accent-rgb: 88, 166, 255; }
	.setting-tile[style*="--accent: green"] { --accent-color: var(--accent-green); --accent-rgb: 63, 185, 80; }
	.setting-tile[style*="--accent: red"] { --accent-color: var(--accent-red); --accent-rgb: 248, 81, 73; }
	.setting-tile[style*="--accent: yellow"] { --accent-color: var(--accent-yellow); --accent-rgb: 210, 153, 34; }
</style>
