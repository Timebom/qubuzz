import { baseUrl } from '$lib';

export type MathStep = {
	description: string;
	expression: string;
	latex: string | null;
};

export type MathState = {
	input: string;
	result: string;
	result_latex: string;
	steps: MathStep[];
	expression_type: string;
	loading: boolean;
	error: string | null;
	executionTime: number;
};

export const mathStore = (() => {
	// Private state using Runes
	let state = $state<MathState>({
		input: '',
		result: '',
		result_latex: '',
		steps: [],
		expression_type: 'evaluation',
		loading: false,
		error: null,
		executionTime: 0
	});

	/**
	 * Evaluates a word problem or math expression via the backend.
	 */
	async function evaluate(query: string) {
		if (!query.trim()) return;

		state.loading = true;
		state.error = null;
		state.input = query;

		try {
			const params = new URLSearchParams({ expression: query });
			const res = await fetch(`${baseUrl}/math/solve?${params}`, {
				method: 'POST',
				headers: { Accept: 'application/json' }
			});

			if (!res.ok) {
				throw new Error(`HTTP ${res.status}: ${await res.text()}`);
			}

			const data = await res.json();

			// Update state with API response
			state.result = data.result || '';
			state.result_latex = data.result_latex || '';
			state.steps = data.steps || [];
			state.expression_type = data.expression_type || 'evaluation';
			state.executionTime = data.execution_time ?? 0;
		} catch (err: any) {
			state.error = err.message || 'Math evaluation failed';
			state.steps = [];
			state.result = 'ERR';
		} finally {
			state.loading = false;
		}
	}

	/**
	 * Seeds the store from an auto_search response without hitting the math endpoint again.
	 * Use when the backend already computed the result inside auto_search.
	 */
	function seedFromAutoSearch(payload: {
		input: string;
		result: string;
		result_latex: string;
		steps: MathStep[];
		expression_type: string;
		executionTime: number | null;
	}) {
		state.input = payload.input;
		state.result = payload.result;
		state.result_latex = payload.result_latex;
		state.steps = payload.steps;
		state.expression_type = payload.expression_type;
		state.executionTime = payload.executionTime || 0;
		state.error = null;
		state.loading = false;
	}

	function reset() {
		state.input = '';
		state.result = '';
		state.result_latex = '';
		state.steps = [];
		state.error = null;
		state.loading = false;
	}

	return {
		// Getters for the UI to consume
		get current() {
			return state;
		},
		get isLoading() {
			return state.loading;
		},
		get error() {
			return state.error;
		},
		// Actions
		evaluate,
		seedFromAutoSearch,
		reset
	};
})();
