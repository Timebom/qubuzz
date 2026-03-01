<script>
	let { title, children } = $props();
</script>

<div>
	{#if title}
		<div class="border-retro-border mb-4 border-b-2 border-dashed pb-3">
			<h3 class="text-text-main text-xl font-bold">{title}</h3>
		</div>
	{/if}
	<div class="text-text-sub">
		{@render children()}
	</div>
</div>
