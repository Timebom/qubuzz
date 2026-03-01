<!-- <script lang="ts">
	interface Props {
		title: string;
		description: string;
		category?: string;
		onclick?: () => void;
	}

	let { title, description, category = 'ITEM', onclick }: Props = $props();
</script>

<button class="retro-item-card group w-full text-left" {onclick}>
	<div class="mb-2 flex items-start justify-between">
		<h4 class="text-lg font-bold text-text-primary tracking-tight transition-colors">
			{title.toUpperCase()}
		</h4>
		<span class="retro-category-badge">{category}</span>
	</div>
	<p class="text-text-secondary text-sm leading-relaxed italic">{description}</p>
</button>

<style>
	.retro-item-card {
		background: var(--card-bg);
		border: 2px solid var(--border-color);
		border-radius: 10px;
		padding: 1.25rem;
		margin-bottom: 1rem;
		box-shadow: 4px 4px 0 var(--shadow-color);
		transition: all 0.2s ease;
		cursor: pointer;
	}

	.retro-item-card:hover {
		transform: translateX(4px);
		border-color: var(--accent-blue);
	}

	.retro-category-badge {
		font-size: 0.75rem;
		font-weight: bold;
		padding: 2px 8px;
		border: 1px solid var(--border-color); /* */
		border-radius: 4px;
		background: var(--bg-tertiary); /* */
		color: var(--text-muted); /* */
	}
</style> -->
<script lang="ts">
	interface Props {
		title: string;
		description: string;
		category?: string;
		trust_score?: number; // From search.json
		onclick?: () => void;
	}

	let { title, description, category = 'ITEM', trust_score = 0, onclick }: Props = $props();

	// Logic to determine trust level and color based on score
	const getTrustLevel = (score: number) => {
		if (score >= 80) return { label: 'HIGH', class: 'trust-high' };
		if (score >= 60) return { label: 'MEDIUM', class: 'trust-medium' };
		return { label: 'LOW', class: 'trust-low' };
	};

	const trust = $derived(getTrustLevel(trust_score));
</script>

<button class="retro-item-card group w-full text-left" {onclick}>
	<div class="mb-2 flex items-start justify-between">
		<div class="flex flex-col gap-1">
			<h4 class="text-text-primary text-lg font-bold tracking-tight transition-colors">
				{title.toUpperCase()}
			</h4>
			<div class="flex gap-2">
				<span class="retro-category-badge">{category}</span>
				<span class="trust-badge {trust.class}">{trust.label} TRUST</span>
			</div>
		</div>
	</div>
	<p class="text-text-secondary text-sm leading-relaxed italic">{description}</p>
</button>

<style>
	.retro-item-card {
		background: var(--card-bg);
		border: 2px solid var(--border-color);
		border-radius: 10px;
		padding: 1.25rem;
		margin-bottom: 1rem;
		box-shadow: 4px 4px 0 var(--shadow-color);
		transition: all 0.2s ease;
		cursor: pointer;
	}

	.retro-item-card:hover {
		transform: translateX(4px);
		border-color: var(--accent-blue);
	}

	.retro-category-badge,
	.trust-badge {
		font-size: 0.7rem;
		font-weight: bold;
		padding: 2px 8px;
		border: 1px solid var(--border-color);
		border-radius: 4px;
		text-transform: uppercase;
	}

	.retro-category-badge {
		background: var(--bg-tertiary);
		color: var(--text-muted);
	}

	/* Trust Score Accent Colors */
	.trust-high {
		background: rgba(34, 197, 94, 0.1); /* Green tint */
		color: var(--accent-green);
		border-color: var(--color-retro-border);
	}

	.trust-medium {
		background: rgba(234, 179, 8, 0.1); /* Yellow tint */
		color: var(--accent-yellow);
		border-color: var(--color-retro-border);
	}

	.trust-low {
		background: rgba(239, 68, 68, 0.1); /* Red tint */
		color: var(--accent-red);
		border-color: var(--color-retro-border);
	}
</style>
