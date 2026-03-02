<script lang="ts">
	import RetroDialog from './RetroDialog.svelte';
	import { authStore, type HistoryItem } from '$lib/stores/auth.svelte';
	import { slide } from 'svelte/transition';

	// State for managing the "History Details" dialog
	let selectedItem = $state<HistoryItem | null>(null);
	let isDialogOpen = $state(false);

	// Derived helper to parse the JSON data safely
	const detailedResults = $derived(() => {
		if (!selectedItem?.data) return [];
		try {
			// Handles both stringified JSON and already parsed objects
			const parsed =
				typeof selectedItem.data === 'string' ? JSON.parse(selectedItem.data) : selectedItem.data;
			return parsed.results || [];
		} catch (e) {
			return [];
		}
	});

	function handleEntryClick(item: HistoryItem) {
		selectedItem = item;
		isDialogOpen = true;
	}

	// Format Unix integer timestamp (seconds or milliseconds) to readable string
	function formatTime(ts: number) {
		// If backend sends seconds, multiply by 1000
		const date = new Date(ts > 10000000000 ? ts : ts * 1000);
		return date.toLocaleString('en-US', {
			month: 'short',
			day: 'numeric',
			hour: '2-digit',
			minute: '2-digit',
			hour12: false
		});
	}

	const sourceColors: Record<string, string> = {
		google: 'text-accent-blue',
		duckduckgo: 'text-accent-green',
		wikipedia: 'text-accent-yellow',
		youtube: 'text-accent-red'
	};
</script>

<div class="history-panel">
	<div class="panel-header">
		<span class="header-title">📜 ACCESS_LOGS</span>
		<span class="header-count">[{authStore.history.length} ITEMS]</span>
	</div>

	{#if authStore.history.length === 0}
		<div class="empty-state">
			<p>NO_LOGS_FOUND</p>
			<small>PERFORM A SEARCH TO POPULATE DATABASE</small>
		</div>
	{:else}
		<div class="log-list">
			{#each authStore.history as item (item.id)}
				<button
					class="log-entry"
					onclick={() => handleEntryClick(item)}
					transition:slide={{ duration: 200 }}
				>
					<div class="log-indicator"></div>
					<div class="log-content">
						<div class="log-top">
							<span class="log-query">{item.query}</span>
							<span class="log-time">{formatTime(item.timestamp)}</span>
						</div>
						<div class="log-meta">
							<span class="log-source" class:text-accent-blue={!sourceColors[item.source]}>
								SOURCE: <span class={sourceColors[item.source] || ''}
									>{item.source.toUpperCase()}</span
								>
							</span>
							<span class="log-id">UID_{item.id.toString().padStart(4, '0')}</span>
						</div>
					</div>
				</button>
			{/each}
		</div>
	{/if}
</div>

<RetroDialog
	isOpen={isDialogOpen}
	title="DATA_RECOVERY_COMPLETE"
	onclose={() => (isDialogOpen = false)}
>
	{#if selectedItem}
		<div class="flex max-h-[70vh] flex-col space-y-4 font-mono">
			<div class="flex items-end justify-between border-b border-white/10 pb-2">
				<div>
					<span class="text-accent-yellow block text-[10px] uppercase">Original_Query</span>
					<p class="text-sm font-bold">"{selectedItem.query}"</p>
				</div>
				<span class="text-text-muted text-[12px]">{formatTime(selectedItem.timestamp)}</span>
			</div>

			<div class="custom-scrollbar history-tab grow space-y-3 overflow-y-auto pr-2">
				<span class="text-text-muted top-0 block px-2 py-1 text-[11px]">
					EXTRACTED_LINKS_FOUND: [{detailedResults().length}]
				</span>

				{#each detailedResults() as result}
					<a href={result.url} target="_blank" rel="noopener noreferrer" class="result-node group">
						<div class="mb-1 flex items-start justify-between">
							<span class="text-accent-blue text-sm font-bold group-hover:underline">
								{result.title}
							</span>
							<span class="text-[10px] opacity-60">LINK↗</span>
						</div>
						<p class="text-text-muted line-clamp-2 text-xs leading-relaxed">
							{result.snippet}
						</p>
					</a>
				{:else}
					<div class="text-center py-8 border border-dashed border-white/10">
						<p class="text-xs text-text-muted">NO_RENDERABLE_DATA_IN_PAYLOAD</p>
					</div>
				{/each}
			</div>
		</div>
	{/if}
</RetroDialog>

<style>
	.history-panel {
		background: var(--bg-tertiary);
		border: 2px solid var(--border-color);
		border-radius: 8px;
		max-height: 400px;
		overflow-y: auto;
		display: flex;
		flex-direction: column;
	}

	.panel-header {
		padding: 0.75rem;
		background: var(--bg-secondary);
		border-bottom: 2px dashed var(--border-color);
		display: flex;
		justify-content: space-between;
		font-family: 'JetBrains Mono', monospace;
		font-size: 10px;
		font-weight: bold;
		position: sticky;
		top: 0;
		z-index: 10;
	}

	.header-title {
		color: var(--accent-yellow);
		letter-spacing: 1px;
	}
	.header-count {
		color: var(--text-muted);
	}

	.log-list {
		display: flex;
		flex-direction: column;
	}

	.log-entry {
		display: flex;
		width: 100%;
		text-align: left;
		padding: 0.75rem 1rem;
		border-bottom: 1px solid rgba(255, 255, 255, 0.05);
		transition: all 0.2s ease;
		background: transparent;
		cursor: pointer;
		position: relative;
	}

	.log-entry:hover {
		background: rgba(255, 255, 255, 0.03);
		transform: translateX(4px);
	}

	.log-indicator {
		width: 3px;
		background: var(--border-color);
		margin-right: 12px;
		border-radius: 2px;
		transition: background 0.2s;
	}

	.log-entry:hover .log-indicator {
		background: var(--accent-yellow);
		box-shadow: 0 0 8px var(--accent-yellow);
	}

	.log-content {
		flex-grow: 1;
	}

	.log-top {
		display: flex;
		justify-content: space-between;
		align-items: center;
		margin-bottom: 4px;
	}

	.log-query {
		font-family: 'JetBrains Mono', monospace;
		font-weight: bold;
		color: var(--text-primary);
		font-size: 0.9rem;
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
		max-width: 60%;
		text-overflow: ellipsis;
	}

	.log-time {
		font-size: 11px;
		color: var(--text-muted);
		font-family: monospace;
	}

	.log-meta {
		display: flex;
		gap: 12px;
		font-size: 11px;
		font-weight: bold;
		letter-spacing: 0.5px;
		color: var(--text-muted);
		font-family: 'JetBrains Mono', monospace;
	}

	.empty-state {
		padding: 3rem 1rem;
		text-align: center;
		font-family: 'JetBrains Mono', monospace;
		color: var(--text-muted);
	}

	.empty-state p {
		font-weight: bold;
		color: var(--accent-red);
		margin-bottom: 4px;
	}
	.result-node {
		display: block;
		background: rgba(255, 255, 255, 0.03);
		border: 1px solid var(--color-retro-border);
		padding: 12px;
		border-radius: 4px;
		transition: all 0.2s ease;
		text-decoration: none !important;
	}

	.result-node:hover {
		background: rgba(255, 255, 255, 0.07);
		border-color: var(--accent-blue);
		transform: translateY(-2px);
		box-shadow: 0 4px 12px rgba(0, 0, 0, 0.3);
	}

	.history-tab {
		background: var(--bg-secondary);
		padding: 12px;
		border-radius: 4px;
	}
</style>
