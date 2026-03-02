<script lang="ts">
	let { type = 'text', value = $bindable(), placeholder = '' } = $props();
</script>

<input
	{type}
	bind:value
	{placeholder}
	class="text-text-main border-retro-border focus:border-retro-blue w-full rounded-lg border-2 bg-(--input-bg) p-3 transition-all focus:outline-none"
/>
