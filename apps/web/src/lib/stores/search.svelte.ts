// src/lib/stores/search.svelte.ts
import { browser } from '$app/environment';
import { baseUrl } from '$lib';

type SearchResult = {
	type: 'general' | 'dictionary' | 'advanced' | 'error';
	title: string;
	snippet?: string;
	url?: string;
	source: string;
	domain?: string;
	result_type?: string;
	trust_score?: number;
	metadata?: Record<string, string>;
	published_at?: string;
	timestamp?: string;
	// Dictionary specific
	word?: string;
	phonetics?: any[];
	meanings?: any[];
	license?: any;
	source_url?: string;
};

type SearchState = {
	query: string;
	results: SearchResult[];
	loading: boolean;
	error: string | null;
	total: number;
	executionTime: number;
	mode: 'general' | 'dictionary' | 'advanced';
};

export const searchStore = (() => {
	let state = $state<SearchState>({
		query: '',
		results: [],
		loading: false,
		error: null,
		total: 0,
		executionTime: 0,
		mode: 'general'
	});

	// let baseUrl: string = 'http://localhost:8000/api/v1';
	// const baseUrl: string =
	// 	typeof import.meta !== 'undefined' && (import.meta as any).env?.PUBLIC_API_BASE_URL
	// 		? `${(import.meta as any).env.PUBLIC_API_BASE_URL}/${(import.meta as any).env.PUBLIC_API_VERSION ?? 'v1'}`
	// 		: 'http://localhost:8000/api/v1';

	async function search(query: string, maxResults = 10, use_ranking = true) {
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

				res = await fetch(`${baseUrl}/advanced-search?${params}`, {
					method: 'GET',
					headers: { Accept: 'application/json' }
				});

				if (!res.ok) {
					throw new Error(`HTTP ${res.status}: ${await res.text()}`);
				}

				data = await res.json();

				state.results = data.results.map((r: any) => ({
					type: 'advanced',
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
			// 2. Fallback to general search
			if (state.mode == 'general') {
				const params = new URLSearchParams({
					q: query,
					max_results: maxResults.toString()
				});

				res = await fetch(`${baseUrl}/search?${params}`, {
					method: 'GET',
					headers: { Accept: 'application/json' }
				});

				if (!res.ok) {
					throw new Error(`HTTP ${res.status}: ${await res.text()}`);
				}

				data = await res.json();

				state.results = data.results.map((r: any) => ({
					type: 'general',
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

	function clear() {
		state.query = '';
		state.results = [];
		state.error = null;
		state.total = 0;
		state.executionTime = 0;
	}

	function setMode(newMode: 'general' | 'dictionary' | 'advanced') {
		state.mode = newMode;
	}

	return {
		get state() {
			return state;
		},
		search,
		clear,
		setMode
	};
})();
