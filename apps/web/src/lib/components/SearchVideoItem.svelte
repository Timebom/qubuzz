<script lang="ts">
	interface Props {
		title: string;
		thumbnailUrl: string;
		duration?: string;
		onclick?: () => void;
	}

	let { title, thumbnailUrl, duration, onclick }: Props = $props();
</script>

<button class="video-result-card" {onclick}>
	<div class="video-container">
		<img src={thumbnailUrl} alt={title} class="retro-media-img" loading="lazy" />
		<div class="pixel-overlay"></div>
		{#if duration}
			<span class="duration-badge">{duration}</span>
		{/if}
	</div>
	<div class="video-info">
		<h4 class="text-text-primary truncate text-left font-bold tracking-tight">
			{title.toUpperCase()}
		</h4>
		<p class="text-retro-red mt-1 text-left font-mono text-[12px] uppercase">
			Media Type: Video_Stream
		</p>
	</div>
</button>

<style>
	.video-result-card {
		width: 100%;
		background: var(--card-bg);
		/* The red border immediately identifies it as video */
		border: 3px solid var(--accent-red);
		border-radius: 12px;
		overflow: hidden;
		box-shadow: 4px 4px 0 var(--shadow-color);
		cursor: pointer;
		transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
		padding: 0;
		margin-bottom: 1rem;
	}

	.video-result-card:hover {
		transform: translateY(-4px);
		box-shadow: 8px 8px 0 var(--shadow-color);
		background: var(--bg-secondary);
	}

	.video-container {
		position: relative;
		aspect-ratio: 16 / 9;
		background: #000;
	}

	.retro-media-img {
		width: 100%;
		height: 100%;
		object-fit: cover;
		opacity: 0.9;
	}

	.pixel-overlay {
		position: absolute;
		inset: 0;
		background: linear-gradient(rgba(18, 16, 16, 0) 50%, rgba(0, 0, 0, 0.08) 50%);
		background-size: 100% 4px;
		pointer-events: none;
	}

	.duration-badge {
		position: absolute;
		bottom: 8px;
		right: 8px;
		background: var(--accent-red);
		color: white;
		padding: 2px 8px;
		font-weight: bold;
		font-size: 11px;
		border-radius: 4px;
		font-family: monospace;
	}

	.video-info {
		padding: 1rem;
	}
</style>
