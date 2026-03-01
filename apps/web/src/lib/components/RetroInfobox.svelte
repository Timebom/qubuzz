<script lang="ts">
	export interface Infobox {
		born?: string;
		occupations?: string;
		occupation?: string;
		years_active?: string;
		partner?: string;
		children?: string;
		education?: string;
		labels?: string;
		origin?: string;
		member_of?: string;
		website?: string;
		hangul?: string;
		other_names?: string;
		genres?: string;
		instrument?: string;
		formerly_of?: string;
		rr?: string;
		mr?: string;
		image_url?: string;
		imageUrl?: string;
		source_url: string;
	}

	interface Props {
		title: string;
		summary?: string;
		infobox: Infobox;
		accentColor?: 'blue' | 'green' | 'red' | 'yellow';
	}

	let { title, summary, infobox, accentColor = 'blue' }: Props = $props();

	const colorClasses = {
		blue: 'var(--accent-blue)',
		green: 'var(--accent-green)',
		red: 'var(--accent-red)',
		yellow: 'var(--accent-yellow)'
	};

	// Determine image source from either key used in the dataset
	const finalImg = $derived(infobox.imageUrl || infobox.image_url);
	const sourceUrl = $derived(infobox.source_url || '#');
</script>

<a href={sourceUrl} target="_blank" rel="noopener noreferrer" class="infobox-link-wrapper">
	<div class="infobox-container" style:--info-accent={colorClasses[accentColor]}>
		<div class="info-header">
			<div class="title-block">
				<h2 class="subject-name">{title.toUpperCase()}</h2>
				{#if infobox.hangul}
					<span class="native-script">[{infobox.hangul}]</span>
				{/if}
			</div>
			<span class="status-badge">DATA_LINK_ESTABLISHED</span>
		</div>

		<div class="info-layout">
			<div class="image-sidebar">
				<div class="image-frame">
					{#if finalImg}
						<a href={finalImg}><img src={finalImg} alt={title} class="subject-img" /></a>
					{:else}
						<div class="no-signal">NO_SIGNAL</div>
					{/if}
				</div>
				<div class="image-meta">REF_SCAN_{title.split(' ').pop()?.toUpperCase()}_V2.0</div>
			</div>

			<div class="data-grid custom-scrollbar">
				<div class="data-row">
					<span class="label">BORN:</span>
					<span class="value">{infobox.born}</span>
				</div>

				<div class="data-row">
					<span class="label">OCCUPATIONS:</span>
					<span class="value">{infobox.occupations || infobox.occupation}</span>
				</div>

				{#if infobox.years_active}
					<div class="data-row">
						<span class="label">YEARS_ACTIVE:</span>
						<span class="value">{infobox.years_active}</span>
					</div>
				{/if}

				{#if infobox.partner}
					<div class="data-row">
						<span class="label">PARTNER:</span>
						<span class="value">{infobox.partner}</span>
					</div>
				{/if}

				{#if infobox.children}
					<div class="data-row">
						<span class="label">CHILDREN:</span>
						<span class="value">{infobox.children}</span>
					</div>
				{/if}

				{#if infobox.education}
					<div class="data-row">
						<span class="label">EDUCATION:</span>
						<span class="value">{infobox.education}</span>
					</div>
				{/if}

				{#if infobox.origin}
					<div class="data-row">
						<span class="label">ORIGIN:</span>
						<span class="value">{infobox.origin}</span>
					</div>
				{/if}

				{#if infobox.member_of}
					<div class="data-row">
						<span class="label">AFFILIATION:</span>
						<span class="value">{infobox.member_of}</span>
					</div>
				{/if}

				{#if infobox.labels}
					<div class="data-row">
						<span class="label">LABELS:</span>
						<span class="value">{infobox.labels}</span>
					</div>
				{/if}

				{#if infobox.website}
					<div class="data-row">
						<span class="label">COMM_LINK:</span>
						<a href={infobox.website} target="_blank" class="value link">{infobox.website}</a>
					</div>
				{/if}
			</div>
		</div>

		{#if summary}
			<div class="summary-box">
				<h3 class="summary-label">[CORE_SUMMARY]</h3>
				<p class="summary-text">{summary}</p>
			</div>
		{/if}

		<div class="info-footer">
			<div class="footer-left">
				<span class="timestamp">SCAN_LOG: {new Date().toLocaleDateString()}</span>
			</div>
			<div class="footer-center">
				<span class="copyright-mark">© WIKIPEDIA</span>
			</div>
			<div class="footer-right">
				<span class="system-code"
					>ID_{title.substring(0, 4).toUpperCase()}_ARCHIVE_00{Math.floor(Math.random() * 99)}</span
				>
			</div>
		</div>
	</div>
</a>

<style>
	.infobox-link-wrapper {
		text-decoration: none;
		color: inherit;
		display: block;
		cursor: pointer;
		transition: transform 0.1s ease;
	}

	.infobox-link-wrapper:hover {
		transform: scale(1.01);
	}

	.infobox-container {
		width: 100%;
		background: var(--bg-primary);
		border: 3px solid var(--border-color);
		border-radius: 12px;
		padding: 1.5rem;
		position: relative;
		overflow: hidden;
		display: flex;
		flex-direction: column;
		box-shadow: 8px 8px 0 var(--shadow-color);
		font-family: 'Courier New', monospace;
		/*transition: transform 0.1s ease, border-color 0.2s ease;
		box-sizing: border-box;
		max-width: 600px;*/
	}
	/*.stretched-link {
		position: absolute;
		inset: 0;
		z-index: 10;
	}
	.pixel-lines {
		position: absolute;
		inset: 0;
		background: linear-gradient(rgba(18, 16, 16, 0) 50%, rgba(0, 0, 0, 0.05) 50%);
		background-size: 100% 4px;
		pointer-events: none;
		z-index: 5;
	}*/

	.info-header {
		display: flex;
		justify-content: space-between;
		align-items: flex-start;
		border-bottom: 2px dashed var(--border-color);
		padding-bottom: 0.75rem;
		margin-bottom: 1.5rem;
	}

	.title-block {
		display: flex;
		flex-direction: column;
		gap: 4px;
	}

	.subject-name {
		font-size: 1.8rem;
		font-weight: 900;
		color: var(--info-accent);
		margin: 0;
		line-height: 1;
	}

	.native-script {
		font-size: 14px;
		color: var(--text-muted);
		opacity: 0.7;
	}

	.status-badge {
		font-size: 10px;
		background: var(--info-accent);
		color: var(--bg-primary);
		padding: 2px 8px;
		font-weight: bold;
		border-radius: 3px;
		letter-spacing: 1px;
	}

	.info-layout {
		display: grid;
		grid-template-columns: 160px 1fr;
		gap: 1.5rem;
		margin-bottom: 1.5rem;
	}

	.image-frame {
		position: relative;
		width: 100%;
		aspect-ratio: 1.2 / 1.5;
		border: 2px solid var(--border-color);
		background: #050505;
		overflow: hidden;
	}

	.subject-img {
		width: 100%;
		height: 100%;
		object-fit: cover;
		filter: grayscale(0.2) contrast(1.2);
	}

	.no-signal {
		height: 100%;
		display: flex;
		align-items: center;
		justify-content: center;
		font-size: 10px;
		color: var(--accent-red);
	}

	/*.pixel-overlay {
		position: absolute;
		inset: 0;
		background: linear-gradient(rgba(18, 16, 16, 0) 50%, rgba(0, 0, 0, 0.2) 50%);
		background-size: 100% 2px;
		pointer-events: none;
	}*/

	.image-meta {
		font-size: 11px;
		color: var(--text-muted);
		margin-top: 6px;
		text-transform: uppercase;
		text-align: center;
	}

	.data-grid {
		display: flex;
		flex-direction: column;
		gap: 10px;
		max-height: 220px;
		overflow-y: auto;
		padding-right: 8px;
	}

	.data-row {
		display: flex;
		flex-direction: column;
		gap: 2px;
	}

	.label {
		color: var(--info-accent);
		font-weight: bold;
		font-size: 12px;
		letter-spacing: 1px;
	}

	.value {
		color: var(--text-primary);
		font-size: 14px;
		line-height: 1.3;
	}

	.value.link {
		color: var(--info-accent);
		text-decoration: none;
		word-break: break-all;
	}

	.summary-box {
		background: var(--bg-secondary);
		border: 1px solid var(--border-color);
		padding: 1rem;
		border-radius: 4px;
		margin-top: 1rem;
		border-left: 4px solid var(--info-accent);
	}

	.summary-label {
		font-size: 12px;
		color: var(--info-accent);
		margin-bottom: 0.75rem;
		font-weight: bold;
	}

	.summary-text {
		font-size: 14px;
		line-height: 1.6;
		color: var(--text-primary);
		margin: 0;
	}

	.info-footer {
		display: flex;
		justify-content: space-between;
		font-size: 12px;
		color: var(--text-muted);
		border-top: 1px solid rgba(255, 255, 255, 0.05);
		padding-top: 0.75rem;
		margin-top: 1rem;
	}

	.copyright-mark {
		font-weight: bold;
		color: var(--info-accent);
		opacity: 0.8;
		letter-spacing: 1px;
	}

	.custom-scrollbar::-webkit-scrollbar {
		width: 4px;
	}
	.custom-scrollbar::-webkit-scrollbar-track {
		background: var(--bg-secondary);
	}
	.custom-scrollbar::-webkit-scrollbar-thumb {
		background: var(--info-accent);
	}
</style>
