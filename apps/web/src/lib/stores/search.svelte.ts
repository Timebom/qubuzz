// src/lib/stores/search.svelte.ts
import { browser } from '$app/environment';
import { baseUrl } from '$lib';
import { authStore } from './auth.svelte';
import { mathStore } from './math.svelte';
import { wikipediaStore } from './wikipedia.svelte';

type SearchResult = {
	type: 'images' | 'videos' | 'math' | 'word_problem' | 'infobox' | 'dictionary' | 'error' | 'auto';
	title: string;
	snippet?: string;
	url?: string;
	source: string;
	domain?: string;
	result_type?: string;
	trust_score?: number;
	metadata?: Record<string, string>;
	published_at?: string;
	thumbnail?: string;
	timestamp?: string;
	// Dictionary specific
	word?: string;
	phonetics?: any[];
	meanings?: any[];
	license?: any;
	source_url?: string;
};

export type PageSummary = {
	url: string;
	status: string;
	source_markdown: string | null;
	summarize_markdown: string | null;
	key_points: string[] | null;
	from_cache: boolean;
	generated_at: number | null;
};

type SearchState = {
	query: string;
	results: SearchResult[];
	loading: boolean;
	summaryLoading: boolean;
	error: string | null;
	total: number;
	executionTime: number;
	mode: 'general' | 'dictionary' | 'advanced' | 'auto';
	currentSummary: PageSummary | null;
	options: {
		include_web: boolean;
		include_images: boolean;
		include_videos: boolean;
		include_wiki: boolean;
	};
};

export const searchStore = (() => {
	let state = $state<SearchState>({
		query: '',
		results: [],
		loading: false,
		summaryLoading: false,
		error: null,
		total: 0,
		executionTime: 0,
		mode: 'auto',
		currentSummary: null,
		options: {
			include_web: true,
			include_images: false,
			include_videos: false,
			include_wiki: false
		}
	});

	function extractWikiTitle(url: string | undefined, fallback: string): string {
		if (!url) return fallback;
		try {
			const path = new URL(url).pathname;
			const titlePart = path.split('/wiki/')[1];
			return titlePart ? decodeURIComponent(titlePart).replace(/_/g, ' ') : fallback;
		} catch {
			return fallback; // Fails gracefully if the URL is completely malformed
		}
	}

	async function search(query: string, maxResults = 20, use_ranking = true) {
		if (!browser || !query.trim()) return;

		state.loading = true;
		state.error = null;
		state.query = query;
		state.results = [];

		try {
			let res: Response;
			let data: any;

			// 1. Dictionary mode priority
			if (state.mode === 'dictionary') {
				res = await fetch(
					`${baseUrl}/dictionary/${encodeURIComponent(query.trim().toLowerCase())}`
				);
				if (res.ok) {
					data = await res.json();
					state.results = [
						{
							title: query,
							source: 'Dictionary',
							type: 'dictionary',
							word: data.word,
							phonetics: data.phonetics ?? [],
							meanings: data.meanings ?? [],
							license: data.license,
							source_url: data.source_url ?? ''
						}
					];
					return;
				} else {
					const errorText = await res.text();
					console.error(`Dictionary endpoint failed: ${res.status} - ${errorText}`);
					state.error = `Word not found (${res.status}).`;
					return;
				}
			}
			if (state.mode == 'advanced') {
				const params = new URLSearchParams({
					q: query,
					max_results: maxResults.toString(),
					use_ranking: use_ranking.toString()
				});
				if (authStore.user) {
					params.set('user_id', authStore.user.id?.toString());
				}

				res = await fetch(`${baseUrl}/advanced-search?${params}`, {
					method: 'GET',
					headers: { Accept: 'application/json' }
				});

				if (!res.ok) {
					throw new Error(`HTTP ${res.status}: ${await res.text()}`);
				}

				data = await res.json();

				state.results = data.results.map((r: any) => ({
					type: 'auto',
					title: r.title || r.name || 'Untitled',
					snippet: r.snippet || r.description || '',
					url: r.url || r.link || '#',
					source: r.source || 'unknown',
					domain: r.domain || 'unknown',
					result_type: r.result_type || 'web',
					trust_score: r.trust_score || 0,
					metadata: r.metadata || {},
					published_at: r.published_at || '',
					timestamp: r.timestamp || ''
				}));

				state.total = data.total_results ?? state.results.length;
				state.executionTime = data.execution_time ?? 0;
				return;
			}
			// 2. Fallback to general search
			if (state.mode == 'general') {
				const params = new URLSearchParams({
					q: query,
					max_results: maxResults.toString()
				});
				if (authStore.user) {
					params.set('user_id', authStore.user.id?.toString());
				}

				res = await fetch(`${baseUrl}/search?${params}`, {
					method: 'GET',
					headers: { Accept: 'application/json' }
				});

				if (!res.ok) {
					throw new Error(`HTTP ${res.status}: ${await res.text()}`);
				}

				data = await res.json();

				state.results = data.results.map((r: any) => ({
					type: 'auto',
					title: r.title || r.name || 'Untitled',
					snippet: r.snippet || r.description || '',
					url: r.url || r.link || '#',
					source: r.source || 'unknown',
					domain: r.domain || 'unknown',
					result_type: r.result_type || 'web',
					trust_score: r.trust_score || 0,
					metadata: r.metadata || {},
					published_at: r.published_at || '',
					timestamp: r.timestamp || ''
				}));

				state.total = data.total_results ?? state.results.length;
				state.executionTime = data.execution_time ?? 0;
			}
		} catch (err: any) {
			state.error = err.message || 'Search failed';
			state.results = [];
			state.total = 0;
		} finally {
			state.loading = false;
		}
	}
	/**
	 * POST /page-summary-markdown
	 * Fetches or generates an AI summary for a specific URL
	 */
	async function getPageSummary(
		url: string,
		forceRegenerate: boolean = false,
		focus: string | null = null
	) {
		state.summaryLoading = true;
		state.error = null;

		try {
			const response = await fetch(`${baseUrl}/page-summary-markdown`, {
				method: 'POST',
				headers: {
					'Content-Type': 'application/json',
					Accept: 'application/json'
				},
				body: JSON.stringify({
					url: url,
					max_length: 10000,
					force_regenerate: forceRegenerate,
					focus: focus
				})
			});

			if (!response.ok) {
				const errorData = await response.json();
				throw new Error(errorData.detail || 'Failed to generate summary');
			}

			const data: PageSummary = await response.json();

			// Store the result in the rune
			state.currentSummary = data;
			return data;
		} catch (err: any) {
			state.error = err.message || 'Summary generation failed';
			state.currentSummary = null;
			throw err;
		} finally {
			state.summaryLoading = false;
		}
	}

	/**
	 * GET /auto-search
	 * Routes to dictionary, math, or full smart search based on query type.
	 */
	async function autoSearch(query: string, maxResults: number = 20) {
		if (!browser || !query.trim()) return;

		state.loading = true;
		state.error = null;
		state.query = query;
		state.results = [];

		try {
			const params = new URLSearchParams({
				q: query,
				max_results: maxResults.toString(),
				include_web: searchStore.state.options.include_web.toString(),
				include_images: searchStore.state.options.include_images.toString(),
				include_videos: searchStore.state.options.include_videos.toString(),
				include_wiki: searchStore.state.options.include_wiki.toString()
			});
			if (authStore.user) {
				params.set('user_id', authStore.user.id?.toString());
			}
			const res = await fetch(`${baseUrl}/auto-search?${params}`, {
				method: 'GET',
				headers: { Accept: 'application/json' }
			});

			if (!res.ok) {
				throw new Error(`HTTP ${res.status}: ${await res.text()}`);
			}

			const data = await res.json(); // Matches auto_search.json structure

			let allResults: SearchResult[] = [];

			if (data.mode == 'dictionary') {
				state.results = [
					{
						title: query,
						source: 'Dictionary',
						type: 'dictionary',
						word: data.result.word,
						phonetics: data.result.phonetics ?? [],
						meanings: data.result.meanings ?? [],
						license: data.result.license,
						source_url: data.result.source_url ?? ''
					}
				];
				return;
			}

			if (data.mode == 'math' || data.mode == 'word_problem') {
				if (data.result) {
					// Backend already solved it — seed the store directly via its setter
					mathStore.seedFromAutoSearch({
						input: query,
						result: data.result.result,
						result_latex: data.result.result_latex ?? '',
						steps: data.result.steps ?? [],
						expression_type: data.result.expression_type ?? 'evaluation',
						executionTime: data.result.execution_time ?? 0
					});
				} else {
					// Fallback: re-evaluate via math endpoint
					await mathStore.evaluate(query);
				}
				state.results = [
					{
						title: query,
						type: data.mode === 'word_problem' ? 'word_problem' : 'math', // ✅ preserve subtype
						source: 'MathSolver'
					}
				];
				return;
			}

			if (data.mode === 'infobox') {
				const cleanTitle = extractWikiTitle(data.result?.infobox?.source_url, query);
				if (data.result) {
					wikipediaStore.seedFromAutoSearch({
						title: cleanTitle,
						pageid: null,
						infobox: data.result.infobox,
						summary: data.result.summary
					});
				}
				state.results = [
					{
						title: cleanTitle,
						type: 'infobox',
						source: 'wikipedia',
						url: data.result?.infobox?.source_url ?? '',
						thumbnail: data.result?.infobox?.image_url ?? ''
					}
				];
				return;
			}

			// Extract web results from the nested result.web array
			if (data.result.web) {
				allResults = data.result.web.map((r: any) => ({
					type: 'auto',
					title: r.title || 'Untitled',
					snippet: r.snippet || '',
					url: r.url || '#',
					source: r.source || 'unknown',
					domain: r.domain || 'unknown',
					result_type: r.result_type,
					trust_score: r.trust_score || 0,
					metadata: r.metadata || {},
					published_at: r.published_at || '',
					timestamp: r.timestamp || ''
				}));
			}

			// We are ignoring videos and images for now as requested
			if (data.result.images) {
				allResults = allResults.concat(
					data.result.images.map((r: any) => ({
						type: 'images',
						title: r.title || 'Untitled',
						snippet: r.snippet || '',
						url: r.url || '#',
						source: r.source || 'unknown',
						domain: r.domain || 'unknown',
						result_type: r.result_type,
						trust_score: r.trust_score || 0,
						metadata: r.metadata || {},
						published_at: r.published_at || '',
						thumbnail: r.thumbnail || '',
						timestamp: r.timestamp || ''
					}))
				);
			}

			if (data.result.videos) {
				allResults = allResults.concat(
					data.result.videos.map((r: any) => ({
						type: 'videos',
						title: r.title || 'Untitled',
						snippet: r.snippet || '',
						url: r.url || '#',
						source: r.source || 'unknown',
						domain: r.domain || 'unknown',
						result_type: r.result_type,
						trust_score: r.trust_score || 0,
						metadata: r.metadata || {},
						published_at: r.published_at || '',
						thumbnail: r.thumbnail || '',
						timestamp: r.timestamp || ''
					}))
				);
			}

			if (data.result.wiki) {
				allResults = allResults.concat(
					data.result.wiki.map((r: any) => ({
						type: 'auto',
						title: r.title || 'Untitled',
						snippet: r.snippet || '',
						url: r.url || '#',
						source: r.source || 'unknown',
						domain: r.domain || 'unknown',
						result_type: r.result_type,
						trust_score: r.trust_score || 0,
						metadata: r.metadata || {},
						published_at: r.published_at || '',
						timestamp: r.timestamp || ''
					}))
				);
			}

			state.results = allResults;
			state.total = allResults.length;
			state.executionTime = data.execution_time ?? 0;
			state.mode = 'auto';
		} catch (err: any) {
			state.error = err.message || 'Auto search failed';
			state.results = [];
			state.total = 0;
		} finally {
			state.loading = false;
		}
	}

	// Function to clear the current summary (useful when closing a dialog)
	function clearSummary() {
		state.currentSummary = null;
	}

	function clear() {
		state.query = '';
		state.results = [];
		state.error = null;
		state.total = 0;
		state.executionTime = 0;
	}

	function setMode(newMode: 'general' | 'dictionary' | 'advanced' | 'auto') {
		state.mode = newMode;
	}

	return {
		get state() {
			return state;
		},
		search,
		autoSearch,
		getPageSummary,
		clearSummary,
		clear,
		setMode
	};
})();
