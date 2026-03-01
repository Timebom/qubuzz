<script lang="ts">
	type RetroColor = 'blue' | 'green' | 'red' | 'yellow';

	interface Props {
	    label?: string;
		checked: boolean;
		color?: RetroColor;
	}

	let { label = 'Toggle Setting', checked = $bindable(), color = 'green'}: Props = $props();

	const colorMap = {
		blue: 'var(--accent-blue)',
		green: 'var(--accent-green)',
		red: 'var(--accent-red)',
		yellow: 'var(--accent-yellow)'
	};
</script>

<button
	type="button"
	class="retro-switch"
	class:is-on={checked}
	style:--active-color={colorMap[color]}
	onclick={() => checked = !checked}
	role="switch"
	aria-checked={checked}
	aria-label={label}
>
	<div class="switch-track">
		<div class="switch-thumb">
			<div class="thumb-detail"></div>
		</div>
	</div>
</button>

<style>
	.retro-switch {
		width: 42px;
		height: 22px;
		background: #1a1b1e; /* Deep recessed track color */
		border: 2px solid var(--border-color);
		border-radius: 4px;
		padding: 2px;
		cursor: pointer;
		position: relative;
		transition: all 0.2s ease;
		box-shadow: inset 0 2px 4px rgba(0,0,0,0.5);
	}

	.switch-track {
		width: 100%;
		height: 100%;
		position: relative;
		display: flex;
		align-items: center;
	}

	.switch-thumb {
		width: 16px;
		height: 14px;
		background: var(--text-muted);
		border: 1px solid var(--border-color);
		border-radius: 2px;
		position: absolute;
		left: 0;
		transition: all 0.2s cubic-bezier(0.175, 0.885, 0.32, 1.275);
		box-shadow: 0 2px 0 rgba(0,0,0,0.3);
		display: flex;
		align-items: center;
		justify-content: center;
	}

	/* Micro-detail on the slider thumb */
	.thumb-detail {
		width: 2px;
		height: 6px;
		background: rgba(0,0,0,0.2);
		border-radius: 1px;
	}

	/* "ON" State */
	.is-on {
		border-color: var(--active-color);
		background: rgba(0, 0, 0, 0.8);
	}

	.is-on .switch-thumb {
		left: calc(100% - 16px);
		background: var(--active-color);
		border-color: var(--text-primary);
		box-shadow: 0 0 10px var(--active-color);
	}

	.retro-switch:hover .switch-thumb {
		filter: brightness(1.2);
	}

	.retro-switch:active .switch-thumb {
		transform: scale(0.9);
	}
</style>
