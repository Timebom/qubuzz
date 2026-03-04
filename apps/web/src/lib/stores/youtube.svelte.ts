import { browser } from '$app/environment';
import { baseUrl } from '$lib';
import { authStore } from './auth.svelte';

type YouTubeResult = {
	type: 'youtube';
	url: string;
	title: string;
	snippet: string;
	videoId: string;
	publishedAt: string;
	channelId: string;
	description: string;
	thumbnails: {
		default: { url: string; width: number; height: number };
		medium: { url: string; width: number; height: number };
		high: { url: string; width: number; height: number };
	};
	channelTitle: string;
	liveBroadcastContent: string;
	publishTime: string;
};

type YouTubeState = {
	query: string;
	results: YouTubeResult[];
	loading: boolean;
	error: string | null;
	total: number;
	nextPageToken: string | null;
};

export const youtubeStore = (() => {
	let state = $state<YouTubeState>({
		query: '',
		results: [],
		loading: false,
		error: null,
		total: 0,
		nextPageToken: null
	});

	async function search(query: string, maxResults = 10) {
		if (!browser || !query.trim()) return;

		state.loading = true;
		state.error = null;
		state.query = query;

		try {
			const params = new URLSearchParams({
				q: query,
				max_results: maxResults.toString()
			});
			if (authStore.user) {
				params.set('user_id', authStore.user.id?.toString());
			}
			// if (pageToken) params.append('page_token', pageToken);

			const res = await fetch(`${baseUrl}/youtube/search?${params}`, {
				method: 'GET',
				headers: { Accept: 'application/json' }
			});

			if (!res.ok) {
				throw new Error(`HTTP ${res.status}: ${await res.text()}`);
			}

			const data = await res.json();

			state.results = data.results.items.map((item: any) => ({
				type: 'youtube',
				url: item.url,
				title: item.title,
				snippet: item.snippet,
				videoId: item.id.videoId,
				publishedAt: item.raw.snippet.publishedAt,
				channelId: item.raw.snippet.channelId,
				description: item.raw.snippet.description,
				thumbnails: item.raw.snippet.thumbnails,
				channelTitle: item.raw.snippet.channelTitle,
				liveBroadcastContent: item.raw.snippet.liveBroadcastContent,
				publishTime: item.raw.snippet.publishTime
			}));

			state.total = data.total_results ?? state.results.length;
			state.nextPageToken = data.results.nextPageToken || null;
		} catch (err: any) {
			state.error = err.message || 'YouTube search failed';
			state.results = [];
			state.total = 0;
			state.nextPageToken = null;
		} finally {
			state.loading = false;
		}
	}

	// async function loadMore() {
	// 	if (state.nextPageToken) {
	// 		await search(state.query, 10);
	// 	}
	// }

	function clear() {
		state.query = '';
		state.results = [];
		state.error = null;
		state.total = 0;
		state.nextPageToken = null;
	}

	return {
		get state() {
			return state;
		},
		search,
		clear
	};
})();
