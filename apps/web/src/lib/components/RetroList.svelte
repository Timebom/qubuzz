<script lang="ts">
	interface Props {
		items: { id: number | string; text: string; subtext?: string }[];
	}

	let { items }: Props = $props();
</script>

<div class="flex flex-col gap-2">
	{#each items as item}
		<div class="p-3 border-b-2 border-dashed border-border-color flex flex-col last:border-0">
			<span class="text-text-main font-bold text-sm uppercase">{item.text}</span>
			{#if item.subtext}
				<span class="text-text-muted text-[10px] italic">{item.subtext}</span>
			{/if}
		</div>
	{/each}
</div>
