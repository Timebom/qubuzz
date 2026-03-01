<script lang="ts">
	let { value = $bindable(), placeholder = '' } = $props();
</script>

<input
	type="text"
	bind:value
	{placeholder}
	class="text-text-main border-retro-border focus:border-retro-blue w-full rounded-lg border-2 bg-(--input-bg) p-3 transition-all focus:outline-none"
/>
