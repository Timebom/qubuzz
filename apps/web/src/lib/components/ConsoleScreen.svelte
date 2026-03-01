<script lang="ts">
	let { children } = $props();
</script>

<div class="bg-secondary border-retro-border mt-2.5 mb-8 rounded-2xl border-4 p-8 shadow-inner">
	{@render children()}
</div>
