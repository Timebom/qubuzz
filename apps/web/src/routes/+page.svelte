<script lang="ts">
	import ConsoleScreen from '$lib/components/ConsoleScreen.svelte';
	import Container from '$lib/components/Container.svelte';
	import SearchBar from '$lib/components/SearchBar.svelte';
	import SearchItem from '$lib/components/SearchItem.svelte';
	import RetroMenu from '$lib/components/RetroMenu.svelte';
	import RetroSettingTile from '$lib/components/RetroSettingTile.svelte';
	import RetroSettingOption from '$lib/components/RetroSettingOption.svelte';
	import RetroDictionary from '$lib/components/RetroDictionary.svelte';
	import RetroCalculator from '$lib/components/RetroCalculator.svelte';
	import RetroInfobox from '$lib/components/RetroInfobox.svelte';
	import RetroMarkdownDialog from '$lib/components/RetroMarkdownDialog.svelte';
	import SearchVideoItem from '$lib/components/SearchVideoItem.svelte';
	import Grid from '$lib/components/Grid.svelte';
	import { searchStore } from '$lib/stores/search.svelte';
	import { youtubeStore } from '$lib/stores/youtube.svelte';
	import { wikipediaStore } from '$lib/stores/wikipedia.svelte';
	import SearchImageItem from '$lib/components/SearchImageItem.svelte';

	let isMenuOpen = $state(false);
	let isSummaryOpen = $state(false);
	let activeSummaryUrl = $state<string | null>(null);
	let activeSummaryTitle = $state<string | null>(null);
	let dictionaryMode = $state(false);
	let mathMode = $state(false);
	let youtubeMode = $state(false);
	let wikiMode = $state(false);
	let advancedMode = $state(false);
	let generalMode = $state(false);
	let showCalculator = $state(false);
	let searchBarRef: HTMLElement | null = $state(null);

	async function handleSearch(manual = false) {
		console.log(
			`handleSearch called with query="${searchStore.state.query}", modes: math=${mathMode}, dict=${dictionaryMode}, yt=${youtubeMode}, wiki=${wikiMode}, search_mode=${searchStore.state.mode}`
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
			await searchStore.search(query);
		} else if (advancedMode) {
			searchStore.setMode('advanced');
			await searchStore.search(query);
		} else if (generalMode) {
			searchStore.setMode('general');
			await searchStore.search(query);
		} else {
			searchStore.setMode('auto');
			await searchStore.autoSearch(query);
		}
	}

	const CALCULATOR_KEYWORDS = [
		'calculator',
		'cal',
		'calc',
		'calcu',
		'bc',
		'math',
		'solve',
		'word problem'
	];

	$effect(() => {
		const q = searchStore.state.query.trim().toLowerCase();

		// 1. Reset everything on empty query
		if (q.length === 0) {
			showCalculator = false;
			mathMode = false;
			dictionaryMode = false;
			youtubeMode = false;
			wikiMode = false;
			advancedMode = false;
			searchStore.clear();
			youtubeStore.clear();
			wikipediaStore.clear();
			return;
		}

		// 2. Auto-detect logic
		const wantsCalculator = CALCULATOR_KEYWORDS.some(
			(trigger) =>
				q === trigger || q.startsWith(trigger) || (q.length >= 3 && trigger.startsWith(q))
		);
		const words = q.split(/\s+/).filter(Boolean);

		if (wantsCalculator && q.length >= 2) {
			mathMode = true;
			dictionaryMode = false;
			youtubeMode = false;
			wikiMode = false;
			advancedMode = false;
		} else if (words.length > 2) {
			dictionaryMode = false;
			mathMode = false;
			youtubeMode = false;
			wikiMode = false;
			advancedMode = false;
			generalMode = false;
		}

		// 3. Safely sync the stores based on the final mode state
		if (mathMode) {
			youtubeStore.clear();
			wikipediaStore.clear();
		} else if (dictionaryMode) {
			searchStore.setMode('dictionary');
			youtubeStore.clear();
			wikipediaStore.clear();
		} else if (advancedMode) {
			searchStore.setMode('advanced');
			youtubeStore.clear();
			wikipediaStore.clear();
		} else if (generalMode) {
			searchStore.setMode('general');
			youtubeStore.clear();
			wikipediaStore.clear();
		} else if (youtubeMode) {
			searchStore.clear();
			wikipediaStore.clear();
		} else if (wikiMode) {
			searchStore.clear();
			youtubeStore.clear();
		} else {
			searchStore.setMode('auto');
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

	// onMount(() => {
	// 	window.addEventListener('keydown', handleGlobalKeydown);
	// 	return () => window.removeEventListener('keydown', handleGlobalKeydown);
	// });

	function isCalculatorQuery(query: string) {
		return CALCULATOR_KEYWORDS.includes(query.trim().toLowerCase());
	}

	async function handleOpenSummary(url: string, title: string) {
		activeSummaryUrl = url;
		activeSummaryTitle = title;
		isSummaryOpen = true;
		try {
			await searchStore.getPageSummary(url);
		} catch (e) {
			console.error('Failed to fetch summary:', e);
		}
	}

	function handleCloseSummary() {
		isSummaryOpen = false;
		activeSummaryUrl = null;
		activeSummaryTitle = null;
		searchStore.clearSummary();
	}
</script>

<svelte:window onkeydown={handleGlobalKeydown} />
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

	<RetroMenu isOpen={isMenuOpen} onclose={() => (isMenuOpen = false)} title="SEARCH CONFIGURATION">
		<div class="flex flex-col gap-2">
			<RetroSettingOption
				label="Search Mode"
				options={['auto', 'general', 'advanced']}
				bind:selected={searchStore.state.mode}
				color="blue"
				cls="grid grid-col gap-2"
			/>
			<!-- <RetroSettingTile
				label="Advanced Mode"
				description="Advanced Web Search"
				bind:checked={advancedMode}
				color="green"
			/>
			<RetroSettingTile
				label="General Mode"
				description="Basic Web Search"
				bind:checked={generalMode}
				color="yellow"
			/> -->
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
		<div class="mt-4 border-t border-white/10 pt-4">
			<p class="text-text-muted mb-3 text-[10px] font-bold tracking-widest uppercase">
				AUTO_DETECTION_FILTERS
			</p>

			<RetroSettingTile
				label="WEB_RESULTS"
				description="Include standard web index"
				bind:checked={searchStore.state.options.include_web}
				color="blue"
			/>

			<RetroSettingTile
				label="IMAGE_DATABASE"
				description="Scan for visual assets"
				bind:checked={searchStore.state.options.include_images}
				color="yellow"
			/>

			<RetroSettingTile
				label="WIKIPEDIA_CORE"
				description="Prioritize knowledge base"
				bind:checked={searchStore.state.options.include_wiki}
				color="green"
			/>

			<RetroSettingTile
				label="VIDEO_STREAMS"
				description="Index multimedia content"
				bind:checked={searchStore.state.options.include_videos}
				color="red"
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
				{:else if result.type === 'math' || result.type === 'word_problem'}
					<RetroCalculator toggleWordProblem={true} />
				{:else if result.type === 'infobox' && wikipediaStore.state.results.length > 0}
					{#each wikipediaStore.state.results as wiki}
						<RetroInfobox
							title={wiki.title}
							summary={wiki.summary}
							infobox={wiki.infobox}
							accentColor="green"
						/>
					{/each}
				{:else if result.type === 'videos'}
					<Grid cls="grid grid-cols-1 gap-4 w-full max-w-4xl mx-auto">
						<SearchVideoItem
							title={result.title}
							thumbnailUrl={result.thumbnail || ''}
							onclick={() => window.open(result.url, '_blank')}
						/>
					</Grid>
				{:else if result.type === 'images'}
					<Grid cls="grid grid-cols-1 gap-4 w-full max-w-4xl mx-auto">
						<SearchImageItem
							title={result.title}
							imageUrl={result.url || ''}
							href={result.url || '#'}
							dimensions={result.metadata?.dimensions || '1920x1080'}
						/>
					</Grid>
					<!-- () => result.url && window.open(result.url, '_blank') -->
				{:else if result.type === 'auto'}
					<SearchItem
						title={result.title || 'Result'}
						description={result.snippet || 'No preview'}
						category={result.domain?.toUpperCase() || 'WEB'}
						trust_score={result.trust_score}
						onclick={() => {
							handleOpenSummary(result.url!, result.title);
						}}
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

<RetroMarkdownDialog
	isOpen={isSummaryOpen}
	url={activeSummaryUrl}
	title={activeSummaryTitle}
	onclose={handleCloseSummary}
	content={searchStore.state.summaryLoading
		? '# ANALYZING_DOCUMENT...\n> Decoding packets and generating intelligence report. Please stay on the line.'
		: searchStore.state.currentSummary?.summarize_markdown ||
			searchStore.state.currentSummary?.source_markdown ||
			'## DATA_UNAVAILABLE\nNo summary could be generated for this source.'}
/>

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
