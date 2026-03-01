<script lang="ts">
	interface Props {
		title: string;
		imageUrl: string;
		dimensions?: string;
		href: string;
	}

	let { title, imageUrl, dimensions = "1920x1080", href }: Props = $props();
</script>

<a {href} class="image-result-card">
	<div class="image-container">
		<img src={imageUrl} alt={title} class="retro-media-img" loading="lazy" />
		<div class="pixel-overlay"></div>
		<span class="dim-badge">{dimensions}</span>
	</div>
	<div class="image-info">
		<h4 class="text-text-primary font-bold text-left truncate tracking-tight">
			{title.toUpperCase()}
		</h4>
		<p class="text-retro-blue text-[12px] mt-1 font-mono uppercase text-left">Media Type: Static_Img</p>
	</div>
</a>

<style>
	.image-result-card {
		display: block;
		text-decoration: none;
		background: var(--card-bg);
		/* Blue border for images */
		border: 3px solid var(--accent-blue);
		border-radius: 12px;
		overflow: hidden;
		box-shadow: 4px 4px 0 var(--shadow-color);
		transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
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
