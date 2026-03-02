<script lang="ts">
	let { type = 'default', onclick, children, disabled = false, cls = '' } = $props();

	const colors: { [key: string]: string } = {
		red: 'border-retro-red text-retro-red',
		blue: 'border-retro-blue text-retro-blue',
		green: 'border-retro-green text-retro-green',
		yellow: 'border-retro-yellow text-retro-green',
		default: 'border-retro-border text-text-main'
	};
</script>

<button class="retro-btn {colors[type]} {cls}" {onclick} {disabled}>
	{@render children()}
</button>
