// src/lib/stores/wikipedia.svelte.ts
import { browser } from '$app/environment';
import type { Infobox } from '$lib/components/RetroInfobox.svelte';
import { baseUrl } from '$lib';
import { authStore } from './auth.svelte';

type WikipediaResult = {
	type: 'wikipedia';
	title: string;
	pageid: number | null;
	infobox: Infobox;
	summary: string;
};

type WikipediaState = {
	query: string;
	results: WikipediaResult[];
	loading: boolean;
	error: string | null;
	total: number;
};

export const wikipediaStore = (() => {
	let state = $state<WikipediaState>({
		query: '',
		results: [],
		loading: false,
		error: null,
		total: 0
	});

	async function search(query: string, category: string = 'other', max_results: number = 5) {
		if (!browser || !query.trim()) return;

		state.loading = true;
		state.error = null;
		state.query = query;

		try {
			const params = new URLSearchParams({
				query: query.trim(),
				category: category.toLowerCase(),
				max_results: max_results.toString()
			});
			if (authStore.user) {
				params.set('user_id', authStore.user.id?.toString());
			}

			const res = await fetch(`${baseUrl}/wikipedia/search?${params}`, {
				method: 'GET',
				headers: { Accept: 'application/json' }
			});

			if (!res.ok) {
				throw new Error(`HTTP ${res.status}: ${await res.text()}`);
			}

			const data = await res.json();

			state.results = data.map((item: any) => ({
				type: 'wikipedia',
				title: item.title,
				url: item.url,
				snippet: item.snippet,
				pageid: item.pageid,
				category: item.category
			}));

			state.total = state.results.length;
		} catch (err: any) {
			state.error = err.message || 'Wikipedia search failed';
			state.results = [];
			state.total = 0;
		} finally {
			state.loading = false;
		}
	}

	async function search_infobox(query: string) {
		if (!browser || !query.trim()) return;

		state.loading = true;
		state.error = null;
		state.query = query;

		try {
			const params = new URLSearchParams({ title: query.trim() });

			const res = await fetch(`${baseUrl}/wikipedia/infobox-summary?${params}`, {
				method: 'GET',
				headers: { Accept: 'application/json' }
			});

			if (!res.ok) {
				throw new Error(`HTTP ${res.status}: ${await res.text()}`);
			}

			const data = await res.json();

			state.results = [
				{
					type: 'wikipedia',
					title: data.title,
					pageid: data.pageid,
					infobox: data.results.infobox,
					summary: data.results.summary
				}
			];

			state.total = state.results.length;
		} catch (err: any) {
			state.error = err.message || 'Wikipedia search failed';
			state.results = [];
			state.total = 0;
		} finally {
			state.loading = false;
		}
	}

	function seedFromAutoSearch(payload: {
		title: string;
		pageid: number | null;
		infobox: any;
		summary: string;
	}) {
		state.results = [
			{
				type: 'wikipedia',
				title: payload.title,
				pageid: payload.pageid,
				infobox: payload.infobox,
				summary: payload.summary
			}
		];
		state.total = 1;
		state.error = null;
	}

	function clear() {
		state.query = '';
		state.results = [];
		state.error = null;
		state.total = 0;
	}

	return {
		get state() {
			return state;
		},
		search,
		search_infobox,
		seedFromAutoSearch,
		clear
	};
})();
