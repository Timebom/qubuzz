import { browser } from '$app/environment';
import { baseUrl } from '$lib';

// Types derived from your models.py
export interface User {
	id: number;
	username: string;
	email: string;
	created_at: string;
	is_active: boolean;
}

export interface HistoryItem {
	id: number;
	source: string;
	query: string;
	data: any;
	timestamp: number;
}

export interface AuthState {
	user: User | null;
	token: string | null;
	isAuthenticated: boolean;
	loading: boolean;
	error: string | null;
	history: HistoryItem[];
}

export const authStore = (() => {
	// Initialize state from localStorage if in browser
	const savedToken = browser ? localStorage.getItem('auth_token') : null;
	const savedUser = browser ? localStorage.getItem('auth_user') : null;

	let state = $state<AuthState>({
		user: savedUser ? JSON.parse(savedUser) : null,
		token: savedToken,
		isAuthenticated: !!savedToken,
		loading: false,
		error: null,
		history: []
	});
	/**
	 * Helper to update local storage and state simultaneously
	 */
	function setSession(token: string | null, user: User | null) {
		state.token = token;
		state.user = user;
		state.isAuthenticated = !!token;

		if (browser) {
			if (token && user) {
				localStorage.setItem('auth_token', token);
				localStorage.setItem('auth_user', JSON.stringify(user));
			} else {
				localStorage.removeItem('auth_token');
				localStorage.removeItem('auth_user');
			}
		}
	}

	/**
	 * POST /register
	 */
	async function register(username: string, email: string, password: string) {
		state.loading = true;
		state.error = null;
		try {
			const response = await fetch(`${baseUrl}/auth/register`, {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({ username, email, password })
			});

			const data = await response.json();
			if (!response.ok) throw new Error(data.detail || 'Registration failed');

			// Log user in automatically after registration as per your UserResponse model
			if (data.token) {
				const { token, ...user } = data;
				setSession(token, user);
			}
			return data;
		} catch (e: any) {
			state.error = e.message;
			throw e;
		} finally {
			state.loading = false;
		}
	}

	/**
	 * POST /login
	 */
	async function login(username: string, password: string, rememberMe = false) {
		state.loading = true;
		state.error = null;
		try {
			const response = await fetch(`${baseUrl}/auth/login`, {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({ username, password, remember_me: rememberMe })
			});

			const data = await response.json();
			if (!response.ok) throw new Error(data.detail || 'Login failed');

			const { token, ...user } = data;
			setSession(token, user);
		} catch (e: any) {
			state.error = e.message;
			throw e;
		} finally {
			state.loading = false;
		}
	}

	/**
	 * POST /logout
	 */
	async function logout() {
		if (!state.token) return;

		try {
			// Call backend to revoke token
			await fetch(`${baseUrl}/auth/logout`, {
				method: 'POST',
				headers: { Authorization: `Bearer ${state.token}` }
			});
		} catch (e) {
			console.error('Logout revocation failed on server', e);
		} finally {
			setSession(null, null);
		}
	}

	/**
	 * POST /verify-token
	 * Can be used in a layout file to check if session is still valid
	 */
	async function verifyToken() {
		if (!state.token) return false;

		try {
			const response = await fetch(`${baseUrl}/auth/verify-token`, {
				method: 'POST',
				headers: {
					'Content-Type': 'application/json',
					Authorization: `Bearer ${state.token}`
				},
				body: JSON.stringify({ token: state.token })
			});

			const data = await response.json();
			if (!response.ok || !data.success) {
				setSession(null, null);
				return false;
			}
			return true;
		} catch {
			setSession(null, null);
			return false;
		}
	}

	/**
	 * POST /forgot-password
	 */
	async function forgotPassword(email: string, newPassword: string) {
		state.loading = true;
		state.error = null;
		try {
			const response = await fetch(`${baseUrl}/auth/forgot-password`, {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({ email, new_password: newPassword })
			});
			const data = await response.json();
			if (!response.ok) throw new Error(data.detail || 'Reset failed');
			return data; // { message, success }
		} catch (e: any) {
			state.error = e.message;
			throw e;
		} finally {
			state.loading = false;
		}
	}

	/**
	 * POST /forgot-username
	 */
	async function forgotUsername(email: string, password: string) {
		state.loading = true;
		state.error = null;
		try {
			const response = await fetch(`${baseUrl}/auth/forgot-username`, {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({ email, password })
			});
			const data = await response.json();
			if (!response.ok) throw new Error(data.detail || 'Recovery failed');
			return data; // { message, username }
		} catch (e: any) {
			state.error = e.message;
			throw e;
		} finally {
			state.loading = false;
		}
	}

	/**
	 * GET /history
	 * Fetches user search history from the backend
	 */
	async function getHistory(limit: number = 50) {
		if (!state.token) return;

		state.loading = true;
		state.error = null;
		try {
			const response = await fetch(`${baseUrl}/auth/history?limit=${limit}`, {
				method: 'GET',
				headers: {
					'Content-Type': 'application/json',
					Authorization: `Bearer ${state.token}`
				}
			});

			const data = await response.json();
			if (!response.ok) throw new Error(data.detail || 'Failed to fetch history');

			state.history = data.results;
			return data;
		} catch (e: any) {
			state.error = e.message;
			throw e;
		} finally {
			state.loading = false;
		}
	}

	return {
		get user() {
			return state.user;
		},
		get token() {
			return state.token;
		},
		get isAuthenticated() {
			return state.isAuthenticated;
		},
		get loading() {
			return state.loading;
		},
		get error() {
			return state.error;
		},
		get history() {
			return state.history;
		},
		login,
		register,
		logout,
		verifyToken,
		forgotPassword,
		forgotUsername,
		getHistory
	};
})();
