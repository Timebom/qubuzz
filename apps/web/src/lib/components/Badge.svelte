<script lang="ts">
	let { color = 'blue', children } = $props();

	const colors: { [key: string]: string } = {
		red: 'bg-retro-red',
		blue: 'bg-retro-blue',
		green: 'bg-retro-green',
		yellow: 'bg-retro-yellow'
	};
</script>

<span
	class="{colors[color]} text-primary rounded border-2 border-current px-3 py-1 text-sm font-bold"
>
	{@render children()}
</span>
