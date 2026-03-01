<script lang="ts">
	interface Props {
		label: string;
		options: string[];
		selected: string;
		color?: 'blue' | 'green' | 'red' | 'yellow';
	}

	let { label, options, selected = $bindable(), color = 'yellow' }: Props = $props();

	const activeColors = {
		blue: 'bg-retro-blue border-text-primary text-white',
		green: 'bg-retro-green border-text-primary text-primary',
		red: 'bg-retro-red border-text-primary text-white',
		yellow: 'bg-retro-yellow border-text-primary text-primary'
	};
</script>

<div class="mb-6">
	<p class="text-[10px] text-text-muted mb-2 uppercase font-bold tracking-widest">{label}</p>
	<div class="grid grid-cols-2 gap-2">
		{#each options as option}
			<button
				onclick={() => selected = option}
				class="py-2 px-3 border-2 rounded font-bold text-xs transition-all uppercase
				{selected === option ? activeColors[color] : 'bg-tertiary border-border-color text-text-muted hover:border-text-muted'}"
			>
				{option}
			</button>
		{/each}
	</div>
</div>
