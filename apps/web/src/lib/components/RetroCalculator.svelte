<script lang="ts">
	import RetroWordProblem from './RetroWordProblem.svelte';
	import RetroToggle from './RetroToggle.svelte';

	let { toggleWordProblem = false } = $props();
	let display = $state('0');
	let equation = $state('');
	let isScientific = $state(false); // State to toggle layouts
	let shouldReset = false;

	function append(value: string) {
		if (display === '0' || shouldReset) {
			display = value;
			shouldReset = false;
		} else {
			display += value;
		}
	}

	function calculate() {
		try {
			// Basic arithmetic logic
			const result = new Function(`return ${display.replace('×', '*').replace('÷', '/')}`)();
			equation = display + ' =';
			display = result.toString();
			shouldReset = true;
		} catch {
			display = 'ERR';
			shouldReset = true;
		}
	}

	// Dynamic button list based on mode
	const scientificButtons = [
		// { l: 'COM', t: 'mode' },
		{ l: 'x!', t: 'func' },
		{ l: '(', t: 'func' },
		{ l: ')', t: 'func' },
		{ l: '%', t: 'func' },
		{ l: 'AC', t: 'clear' },
		{ l: 'DEL', t: 'clear' },
		{ l: 'Inv', t: 'util' },
		{ l: 'sin', t: 'func' },
		{ l: 'ln', t: 'func' },
		{ l: '7', t: 'num' },
		{ l: '8', t: 'num' },
		{ l: '9', t: 'num' },
		{ l: '÷', t: 'op' },
		{ l: 'π', t: 'util' },
		{ l: 'cos', t: 'func' },
		{ l: 'log', t: 'func' },
		{ l: '4', t: 'num' },
		{ l: '5', t: 'num' },
		{ l: '6', t: 'num' },
		{ l: '×', t: 'op' },
		{ l: 'e', t: 'util' },
		{ l: 'tan', t: 'func' },
		{ l: '√', t: 'func' },
		{ l: '1', t: 'num' },
		{ l: '2', t: 'num' },
		{ l: '3', t: 'num' },
		{ l: '-', t: 'op' },
		{ l: 'Ans', t: 'util' },
		{ l: 'EXP', t: 'func' },
		{ l: 'xʸ', t: 'func' },
		{ l: '0', t: 'num' },
		{ l: '.', t: 'num' },
		{ l: '=', t: 'eq' },
		{ l: '+', t: 'op' }
	];

	const compactButtons = [
		// { l: 'SCI', t: 'mode' },
		{ l: '', t: '' },
		{ l: '', t: '' },
		{ l: 'AC', t: 'clear' },
		{ l: 'DEL', t: 'clear' },
		{ l: '÷', t: 'op' },
		{ l: '7', t: 'num' },
		{ l: '8', t: 'num' },
		{ l: '9', t: 'num' },
		{ l: '×', t: 'op' },
		{ l: '4', t: 'num' },
		{ l: '5', t: 'num' },
		{ l: '6', t: 'num' },
		{ l: '-', t: 'op' },
		{ l: '1', t: 'num' },
		{ l: '2', t: 'num' },
		{ l: '3', t: 'num' },
		{ l: '+', t: 'op' },
		{ l: '0', t: 'num' },
		{ l: '.', t: 'num' },
		{ l: '=', t: 'eq' }
	];

	let currentButtons = $derived(isScientific ? scientificButtons : compactButtons);
</script>

<div class="calc-module" class:wide={isScientific}>
	<div class="calc-top-bar">
		<div class="toggle-group">
			<span class="toggle-label">WORD_SOLVER</span>
			<RetroToggle bind:checked={toggleWordProblem} color="yellow" />
		</div>
		<div class="status-indicators">
			{#if toggleWordProblem}
				<span class="led active yellow">EXTENDED_OS</span>
			{:else}
				<span class="led" class:active={!isScientific}>BASIC</span>
				<span class="led" class:active={isScientific}>SCI</span>
			{/if}
		</div>
	</div>
	{#if toggleWordProblem}
		<RetroWordProblem />
	{:else}
		<div class="calc-screen">
			<div class="scanlines"></div>
			<div class="history">{equation}</div>
			<div class="current">{display}</div>
		</div>

		<div class="button-grid" style:grid-template-columns="repeat({isScientific ? 7 : 4}, 1fr)">
			{#each currentButtons as btn}
				<button
					class="retro-btn type-{btn.t}"
					onclick={() => {
						// if (btn.t === 'mode') isScientific = !isScientific;
						if (btn.t === 'clear') {
							display = '0';
							equation = '';
						} else if (btn.t === '') {
						} else if (btn.t === 'eq') calculate();
						else append(btn.l);
					}}
				>
					{btn.l}
				</button>
			{/each}
		</div>
	{/if}
</div>

<style>
	.calc-module {
		background: var(--bg-primary);
		border: 3px solid var(--border-color);
		border-radius: 12px;
		padding: 1.25rem;
		width: 100%;
		/*max-width: 320px;*/
		transition: max-width 0.3s ease-in-out;
		box-shadow: 8px 8px 0 var(--shadow-color);
	}

	/*.calc-module.wide {
		max-width: 650px;
	}*/

	.calc-screen {
		background: #000;
		border: 2px solid var(--border-color);
		border-radius: 8px;
		padding: 1rem;
		margin-bottom: 1.5rem;
		height: 100px;
		display: flex;
		flex-direction: column;
		justify-content: space-between;
		align-items: flex-end;
		position: relative;
	}

	.scanlines {
		position: absolute;
		inset: 0;
		background: linear-gradient(rgba(18, 16, 16, 0) 50%, rgba(0, 0, 0, 0.1) 50%);
		background-size: 100% 4px;
		pointer-events: none;
	}

	.history {
		color: var(--text-muted);
		font-size: 12px;
		font-family: monospace;
	}
	.current {
		color: var(--accent-green);
		font-size: 2.2rem;
		font-weight: bold;
		font-family: monospace;
	}

	.button-grid {
		display: grid;
		gap: 8px;
	}

	.retro-btn {
		background: var(--bg-secondary);
		border: 1px solid var(--border-color);
		border-bottom: 3px solid var(--shadow-color);
		border-radius: 6px;
		color: var(--text-primary);
		padding: 12px 4px;
		font-size: 14px;
		font-weight: bold;
		text-transform: uppercase;
		font-family: 'Courier New', monospace;
		transition: all 0.1s;
		cursor: pointer;
	}

	.retro-btn:active {
		transform: translateY(2px);
		border-bottom-width: 1px;
	}

	/* Mode Toggle Button Style */
	.type-mode {
		background: var(--bg-tertiary);
		color: var(--accent-yellow);
		border-color: var(--accent-yellow);
	}

	.calc-top-bar {
		display: flex;
		justify-content: space-between;
		align-items: center;
		margin-bottom: 1.25rem;
		padding: 0 4px;
		position: relative;
		z-index: 20;
	}

	.toggle-group {
		display: flex;
		align-items: center;
		gap: 5px;
	}

	.type-num {
		background: rgba(255, 255, 255, 0.05);
	}
	.type-func,
	.type-util {
		color: var(--accent-blue);
		opacity: 0.8;
	}
	.type-op {
		color: var(--accent-blue);
		font-size: 14px;
	}
	.type-clear {
		color: var(--accent-red);
	}
	.type-eq {
		background: var(--accent-blue);
		color: white;
		border-color: var(--text-primary);
	}
	.retro-key.red {
		color: var(--accent-red);
		border-color: var(--accent-red);
		background: rgba(248, 81, 73, 0.05);
	}
	.retro-key.blue {
		color: var(--accent-blue);
		border-color: var(--accent-blue);
		background: rgba(88, 166, 255, 0.05);
	}
	.retro-key.green {
		color: var(--accent-green);
		border-color: var(--accent-green);
		background: rgba(63, 185, 80, 0.05);
	}
	.toggle-label {
		font-size: 14px;
		font-weight: bold;
		color: var(--accent-yellow);
		margin-right: 6px;
	}
	.led.active {
		color: var(--accent-green);
		text-shadow: 0 0 5px var(--accent-green);
		margin-left: 0.5rem;
	}
	.led {
		margin-left: 0.5rem;
	}
</style>
