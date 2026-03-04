<script lang="ts">
	interface Props {
		title: string;
		imageUrl: string;
		dimensions?: string;
		href: string;
	}

	let { title, imageUrl, href }: Props = $props();

	let dimensions = $state('Loading...');

	function handleImageLoad(e: Event) {
		const img = e.target as HTMLImageElement;
		dimensions = `${img.naturalWidth}x${img.naturalHeight}`;
	}
</script>

<a {href} target="_blank" class="image-result-card">
	<div class="image-container">
		<img
			src={imageUrl}
			alt={title}
			class="retro-media-img"
			loading="lazy"
			onload={handleImageLoad}
		/>
		<div class="pixel-overlay"></div>
		<span class="dim-badge">{dimensions}</span>
	</div>
	<div class="image-info">
		<h4 class="text-text-primary truncate text-left font-bold tracking-tight">
			{title.toUpperCase()}
		</h4>
		<p class="text-retro-blue mt-1 text-left font-mono text-[12px] uppercase">
			Media Type: Static_Img
		</p>
	</div>
</a>

<style>
	.image-result-card {
		display: flex;
		flex-direction: column;
		text-decoration: none;
		background: var(--card-bg);
		/* Blue border for images */
		border: 3px solid var(--accent-blue);
		border-radius: 12px;
		overflow: hidden;
		box-shadow: 4px 4px 0 var(--shadow-color);
		transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
		margin-bottom: 1rem;
	}

	.image-result-card:hover {
		transform: translateY(-4px);
		box-shadow: 8px 8px 0 var(--shadow-color);
		background: var(--bg-secondary);
	}

	.image-container {
		position: relative;
		aspect-ratio: 16 / 9;
		background: #000;
	}

	.retro-media-img {
		width: 100%;
		height: 100%;
		object-fit: contain;
		image-rendering: auto;
		opacity: 0.9;
		transition: transform 0.3s ease;
	}

	.pixel-overlay {
		position: absolute;
		inset: 0;
		background: linear-gradient(rgba(18, 16, 16, 0) 50%, rgba(0, 0, 0, 0.08) 50%);
		background-size: 100% 4px;
		pointer-events: none;
	}

	.dim-badge {
		position: absolute;
		bottom: 8px;
		right: 8px;
		background: var(--accent-blue);
		color: white;
		padding: 2px 8px;
		font-weight: bold;
		font-size: 11px;
		border-radius: 4px;
		font-family: monospace;
	}

	.image-info {
		padding: 1rem;
	}
</style>
