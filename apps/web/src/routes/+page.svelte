<script lang="ts">
	import ConsoleScreen from '$lib/components/ConsoleScreen.svelte';
	import Container from '$lib/components/Container.svelte';
	import SearchBar from '$lib/components/SearchBar.svelte';
	import SearchItem from '$lib/components/SearchItem.svelte';
	import RetroMenu from '$lib/components/RetroMenu.svelte';
	import RetroSettingTile from '$lib/components/RetroSettingTile.svelte';
	import RetroDictionary from '$lib/components/RetroDictionary.svelte';
	import RetroCalculator from '$lib/components/RetroCalculator.svelte';
	import RetroInfobox from '$lib/components/RetroInfobox.svelte';
	import SearchVideoItem from '$lib/components/SearchVideoItem.svelte';
	import Grid from '$lib/components/Grid.svelte';
	import { searchStore } from '$lib/stores/search.svelte';
	import { youtubeStore } from '$lib/stores/youtube.svelte';
	import { wikipediaStore } from '$lib/stores/wikipedia.svelte';
	import { onMount } from 'svelte';

	let isMenuOpen = $state(false);
	let dictionaryMode = $state(false);
	let mathMode = $state(false);
	let youtubeMode = $state(false);
	let wikiMode = $state(false);
	let advancedMode = $state(false);
	let showCalculator = $state(false);
	let searchBarRef: HTMLElement | null = $state(null);

	async function handleSearch(manual = false) {
		console.log(
			`handleSearch called with query="${searchStore.state.query}", modes: math=${mathMode}, dict=${dictionaryMode}, yt=${youtubeMode}, wiki=${wikiMode}`
		);
		const query = searchStore.state.query.trim();
		if (!query) return;
		if (mathMode && isCalculatorQuery(searchStore.state.query)) {
			showCalculator = true;
			return;
		} else if (youtubeMode) {
			await youtubeStore.search(searchStore.state.query);
		} else if (wikiMode) {
			await wikipediaStore.search_infobox(searchStore.state.query);
		} else if (dictionaryMode) {
			searchStore.setMode('dictionary');
		} else if (advancedMode) {
			searchStore.setMode('advanced');
		} else {
			searchStore.setMode('general');
		}
		await searchStore.search(query, 10);
	}

	const CALCULATOR_KEYWORDS = [
		'calculator',
		'cal',
		'calc',
		'calcu',
		'calculate',
		'bc',
		'math',
		'solve',
		'word problem'
	];
	// Watch for query changes and auto-adapt modes + trigger search
	// $effect(() => {
	// 	const q = searchStore.state.query.trim().toLowerCase();
	// 	if (q.length === 0) {
	// 		// Reset modes on empty
	// 		showCalculator = false;
	// 		mathMode = false;
	// 		dictionaryMode = false;
	// 		youtubeMode = false;
	// 		wikiMode = false;
	// 		advancedMode = false;
	// 		searchStore.clear();
	// 		youtubeStore.clear();
	// 		wikipediaStore.clear();
	// 		return;
	// 	}
	// 	const wantsCalculator = CALCULATOR_KEYWORDS.some(
	// 		(trigger) =>
	// 			q === trigger || q.startsWith(trigger) || (q.length >= 3 && trigger.startsWith(q))
	// 	);
	// 	if (wantsCalculator && q.length >= 2) {
	// 		mathMode = true;
	// 		dictionaryMode = false;
	// 		youtubeMode = false;
	// 		wikiMode = false;
	// 		advancedMode = false;
	// 		return; // ← important: stop here — don't check dictionary
	// 	}

	// 	const words = q.split(/\s+/).filter(Boolean);
	// 	if (words.length === 1 && words[0].length >= 3) {
	// 		if (
	// 			!CALCULATOR_KEYWORDS.includes(words[0]) &&
	// 			!CALCULATOR_KEYWORDS.some((k) => words[0].startsWith(k))
	// 		) {
	// 			dictionaryMode = true;
	// 			mathMode = false;
	// 			youtubeMode = false;
	// 			wikiMode = false;
	// 			advancedMode = false;
	// 			return;
	// 		}
	// 	}

	// 	if (words.length > 2) {
	// 		dictionaryMode = false;
	// 		mathMode = false;
	// 		youtubeMode = false;
	// 		wikiMode = false;
	// 		advancedMode = false; // Or set to true if you want advanced as default for complex querie
	// 		return;
	// 	}
	// });

	// Existing mode toggle effect (manual via menu)
	$effect(() => {
		console.log(
			`Manual mode change: math=${mathMode}, dict=${dictionaryMode}, yt=${youtubeMode}, wiki=${wikiMode}, advanced=${advancedMode}`
		);
		// Clear stores when modes change manually
		if (mathMode) {
			dictionaryMode = false;
			youtubeMode = false;
			wikiMode = false;
			advancedMode = false;
			console.log('none');
			youtubeStore.clear();
			wikipediaStore.clear();
		} else if (dictionaryMode) {
			mathMode = false;
			youtubeMode = false;
			wikiMode = false;
			advancedMode = false;
			searchStore.setMode('dictionary');
			youtubeStore.clear();
			wikipediaStore.clear();
		} else if (youtubeMode) {
			mathMode = false;
			dictionaryMode = false;
			wikiMode = false;
			advancedMode = false;
			searchStore.clear();
			wikipediaStore.clear();
		} else if (wikiMode) {
			mathMode = false;
			dictionaryMode = false;
			youtubeMode = false;
			advancedMode = false;
			searchStore.clear();
			youtubeStore.clear();
		} else if (advancedMode) {
			mathMode = false;
			dictionaryMode = false;
			youtubeMode = false;
			wikiMode = false;
			searchStore.setMode('advanced');
			youtubeStore.clear();
			wikipediaStore.clear();
		} else {
			searchStore.setMode('general');
			youtubeStore.clear();
			wikipediaStore.clear();
		}
	});

	function handleGlobalKeydown(e: KeyboardEvent) {
		// Only trigger if the user isn't already typing in an input or textarea.
		const activeElem = document.activeElement?.tagName;
		if (activeElem === 'INPUT' || activeElem === 'TEXTAREA') return;

		if (e.key === '/') {
			e.preventDefault();
			const input = searchBarRef?.querySelector('input');
			input?.focus();
		}
	}

	function handleSearchKeydown(e: KeyboardEvent) {
		if (e.key === 'Enter') {
			handleSearch(true);
		}
	}

	onMount(() => {
		window.addEventListener('keydown', handleGlobalKeydown);
		return () => window.removeEventListener('keydown', handleGlobalKeydown);
	});

	function isCalculatorQuery(query: string) {
		return CALCULATOR_KEYWORDS.includes(query.trim().toLowerCase());
	}
</script>

<Container>
	<ConsoleScreen><h2 class="title-text">SERI</h2></ConsoleScreen>
	<div bind:this={searchBarRef}>
		<SearchBar
			bind:value={searchStore.state.query}
			placeholder="Search Anything..."
			onMenuClick={() => {
				isMenuOpen = true;
			}}
			onSearchClick={() => handleSearch(false)}
			onkeydown={handleSearchKeydown}
		/>
	</div>

	<RetroMenu isOpen={isMenuOpen} onclose={() => (isMenuOpen = false)} title="SYSTEM CONFIGURATION">
		<div class="flex flex-col gap-2">
			<RetroSettingTile
				label="Advanced Search Mode"
				description="Reranked Search"
				bind:checked={advancedMode}
				color="green"
			/>
			<RetroSettingTile
				label="Dictionary Mode"
				description="Lookup word definitions first"
				bind:checked={dictionaryMode}
				color="blue"
			/>
			<RetroSettingTile
				label="Math Solver Mode"
				description="Solve equations & expressions"
				bind:checked={mathMode}
				color="yellow"
			/>
			<RetroSettingTile
				label="Youtube Search Mode"
				description="Search for videos"
				bind:checked={youtubeMode}
				color="red"
			/>
			<RetroSettingTile
				label="Wikipedia Mode"
				description="Fetch info & infobox"
				bind:checked={wikiMode}
				color="green"
			/>
		</div>
	</RetroMenu>

	<div class="mt-6">
		{#if searchStore.state.loading || youtubeStore.state.loading || wikipediaStore.state.loading}
			<div class="py-12 text-center opacity-70">
				<p class="animate-pulse text-lg">QUERYING SEARCH RESULTS</p>
			</div>
		{:else if youtubeMode && youtubeStore.state.results.length > 0}
			<Grid cls="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
				{#each youtubeStore.state.results as video}
					<SearchVideoItem
						title={video.title}
						thumbnailUrl={video.thumbnails.high.url}
						duration="N/A"
						onclick={() => window.open(video.url, '_blank')}
					/>
				{/each}
			</Grid>
		{:else if wikiMode && wikipediaStore.state.results.length > 0}
			{#each wikipediaStore.state.results as wiki}
				<RetroInfobox
					title={wiki.title}
					summary={wiki.summary}
					infobox={wiki.infobox}
					accentColor="green"
				/>
			{/each}
		{:else if mathMode && isCalculatorQuery(searchStore.state.query) && showCalculator}
			<RetroCalculator />
		{:else if searchStore.state.results.length > 0}
			{#each searchStore.state.results as result}
				{#if result.type === 'dictionary'}
					<RetroDictionary
						data={{
							word: result.word || '',
							phonetics: result.phonetics || [],
							meanings: result.meanings || [],
							license: result.license,
							source_url: result.source_url || '#'
						}}
						accentColor="blue"
					/>
				{:else if result.type === 'advanced'}
					<SearchItem
						title={result.title || 'Result'}
						description={result.snippet || 'No preview'}
						category={result.domain?.toUpperCase() || 'WEB'}
						trust_score={result.trust_score}
						onclick={() => result.url && window.open(result.url, '_blank')}
					/>
				{:else if result.type === 'general'}
					<SearchItem
						title={result.title || 'Result'}
						description={result.snippet || 'No preview'}
						category={result.domain?.toUpperCase() || 'WEB'}
						trust_score={result.trust_score}
						onclick={() => result.url && window.open(result.url, '_blank')}
					/>
				{:else if result.type === 'error'}
					<div
						class="border-retro-red text-retro-red rounded border-2 border-dashed p-6 text-center"
					>
						<p class="font-bold">ERROR</p>
						<p>{result.snippet}</p>
					</div>
				{/if}
			{/each}
		{:else if searchStore.state.query || youtubeStore.state.query || wikipediaStore.state.query}
			<div
				class="border-retro-border rounded border-2 border-dashed p-8 py-10 text-center opacity-60"
			>
				<p>NO RESULTS • Try another query</p>
			</div>
		{:else}
			<div class="py-12 text-center opacity-50">
				<p>Type your question above • Use modes for focused results</p>
			</div>
		{/if}
	</div>
</Container>

<style>
	.title-text {
		font-family: 'Courier New', monospace;
		text-align: center;
		font-size: 2.8rem;
		letter-spacing: 4px;
		color: var(--text-primary);
		text-shadow: 3px 3px 0 var(--shadow-color);
	}
</style>
