<script lang="ts">
	interface Props {
		label: string;
		options: string[];
		selected: string;
		color?: 'blue' | 'green' | 'red' | 'yellow';
		cls?: string;
	}

	let {
		label,
		options,
		selected = $bindable(),
		color = 'yellow',
		cls = 'grid grid-cols-2 gap-2'
	}: Props = $props();

	const activeColors = {
		blue: 'bg-retro-blue border-text-primary text-white',
		green: 'bg-retro-green border-text-primary text-primary',
		red: 'bg-retro-red border-text-primary text-white',
		yellow: 'bg-retro-yellow border-text-primary text-primary'
	};
</script>

<div class="mb-6">
	<p class="text-text-muted mb-2 text-[10px] font-bold tracking-widest uppercase">{label}</p>
	<div class={cls}>
		{#each options as option}
			<button
				onclick={() => (selected = option)}
				class="rounded border-2 px-3 py-2 text-xs font-bold uppercase transition-all
				{selected === option
					? activeColors[color]
					: 'bg-tertiary border-border-color text-text-muted hover:border-text-muted'}"
			>
				{option}
			</button>
		{/each}
	</div>
</div>
