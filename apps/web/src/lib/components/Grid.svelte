<script lang="ts">
	let { children, cls = "grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-3" } = $props();
</script>

<div class={cls}>
	{@render children()}
</div>
