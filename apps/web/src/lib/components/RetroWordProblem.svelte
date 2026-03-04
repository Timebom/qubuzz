<script lang="ts">
	import RetroInput from './RetroInput.svelte';
	import { mathStore } from '$lib/stores/math.svelte';
	import { onMount } from 'svelte';

	const math = mathStore;

	let searchQuery = $state('');
	onMount(() => {
		if (mathStore.current.input.length > 0) {
			searchQuery = mathStore.current.input;
		}
	});

	$effect(() => {
		if (searchQuery.length == 0) {
			math.reset();
		}
	});
	async function triggerEvaluation() {
		if (searchQuery.trim().length > 0) {
			await math.evaluate(searchQuery);
		}
	}
</script>

<div class="expanded-screen">
	<div class="query-container">
		<div class="query-label">
			<span class="label-text">ENTER_WORD_PROBLEM</span>
		</div>
		<form
			class="input-wrapper"
			onsubmit={(e) => {
				e.preventDefault();
				triggerEvaluation();
			}}
		>
			<RetroInput bind:value={searchQuery} placeholder="e.g., 50 percent of 200..." />
		</form>
		<div class="query-hint">
			{#if math.isLoading}
				<span class="status-blink">PROCESSING...</span>
			{:else}
				PRESS [ENTER] TO EVALUATE
			{/if}
		</div>
	</div>

	<div class="header-meta">
		<span class="protocol">STATUS: {math.isLoading ? 'BUSY' : 'READY'}</span>
		<span class="status-blink"
			>{#if math.current.executionTime}
				<span class="timestamp">TIME: {math.current.executionTime}ms</span>
			{/if}
		</span>
	</div>

	{#if math.error}
		<div class="error-block">
			<div class="error-text">SYSTEM_ERROR: {math.error}</div>
		</div>
	{/if}

	{#if math.current.result && !math.isLoading}
		<div class="result-block">
			<div class="equation-line">FINAL_COMPUTATION</div>
			<div class="main-display">{math.current.result_latex || math.current.result}</div>
		</div>

		<div class="log-viewport custom-scrollbar">
			<div class="log-header">COMPUTATION_LOG_STEPS</div>

			{#each math.current.steps as step, i}
				<div class="step-entry">
					<div class="step-sidebar">
						<span class="step-num">0{i + 1}</span>
						<div class="connector"></div>
					</div>
					<div class="step-content">
						<div class="step-desc">{step.description.toUpperCase()}</div>
						<div class="step-expr">{step.expression}</div>
					</div>
				</div>
			{/each}

			<div class="terminal-end">*** END OF ANALYSIS ***</div>
		</div>
	{/if}
</div>

<style>
	.expanded-screen {
		display: flex;
		flex-direction: column;
		height: 100%;
		gap: 12px;
	}

	/* Search Input Styling */
	.query-container {
		background: rgba(255, 255, 255, 0.04);
		padding: 10px;
		border: 1px solid var(--border-color);
		border-radius: 6px;
		margin-bottom: 4px;
	}

	.query-label {
		display: flex;
		gap: 6px;
		margin-bottom: 6px;
		font-family: 'Courier New', monospace;
	}

	.label-text {
		color: var(--text-muted);
		font-size: 11px;
		font-weight: bold;
	}

	.query-hint {
		font-size: 10px;
		color: var(--text-muted);
		margin-top: 6px;
		text-align: right;
		opacity: 0.6;
	}

	/* Result & Meta Styling */
	.header-meta {
		display: flex;
		justify-content: space-between;
		font-size: 10px;
		color: var(--text-muted);
		border-bottom: 1px solid rgba(255, 255, 255, 0.1);
		padding-bottom: 4px;
	}

	.status-blink {
		color: var(--accent-green);
		animation: blink 1.5s infinite;
	}
	@keyframes blink {
		50% {
			opacity: 0;
		}
	}

	.error-block {
		background: rgba(255, 0, 0, 0.1);
		border: 1px solid var(--accent-red);
		padding: 8px;
		margin: 10px 0;
		border-radius: 4px;
	}

	.error-text {
		color: var(--accent-red);
		font-size: 11px;
		font-family: monospace;
		font-weight: bold;
	}

	.result-block {
		text-align: right;
		background: #000;
		border: 2px solid var(--color-retro-border);
		padding: 1rem;
		box-shadow: inset 0 0 20px #000;
	}
	.equation-line {
		font-size: 12px;
		color: var(--accent-yellow);
		margin-bottom: 4px;
	}
	.main-display {
		font-size: 2.2rem;
		color: var(--accent-green);
		font-weight: bold;
		line-height: 1;
	}

	.log-viewport {
		flex: 1;
		overflow-y: auto;
		background: rgba(250, 250, 250, 0.04);
		border-radius: 4px;
		padding: 10px;
	}

	.log-header {
		font-size: 12px;
		font-weight: bold;
		color: var(--accent-yellow);
		margin-bottom: 15px;
		letter-spacing: 1px;
	}

	.step-entry {
		display: flex;
		gap: 12px;
		margin-bottom: 12px;
	}
	.step-sidebar {
		display: flex;
		flex-direction: column;
		align-items: center;
		width: 20px;
	}
	.step-num {
		font-size: 10px;
		background: var(--accent-yellow);
		color: #000;
		padding: 2px 4px;
		font-weight: bold;
		border-radius: 2px;
	}
	.connector {
		flex: 1;
		width: 1px;
		background: rgba(255, 255, 255, 0.2);
		margin-top: 4px;
	}
	.step-desc {
		font-size: 12px;
		color: var(--text-secondary);
		font-weight: bold;
	}
	.step-expr {
		font-size: 14px;
		color: var(--text-muted);
		font-family: monospace;
	}

	.terminal-end {
		font-size: 10px;
		text-align: center;
		color: var(--text-muted);
		margin-top: 10px;
		opacity: 0.5;
	}

	.custom-scrollbar::-webkit-scrollbar {
		width: 4px;
	}
	.custom-scrollbar::-webkit-scrollbar-track {
		background: transparent;
	}
	.custom-scrollbar::-webkit-scrollbar-thumb {
		background: var(--accent-yellow);
		border-radius: 10px;
	}
</style>
