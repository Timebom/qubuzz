import { browser } from '$app/environment';

// class ThemeState {
// 	current = $state(browser ? localStorage.getItem('theme') || 'light' : 'light');

// 	toggle() {
// 		this.current = this.current === 'light' ? 'dark' : 'light';
// 		if (browser) {
// 			localStorage.setItem('theme', this.current);
// 			if (this.current === 'dark') {
// 				document.documentElement.setAttribute('data-theme', 'dark');
// 			} else {
// 				document.documentElement.removeAttribute('data-theme');
// 			}
// 		}
// 	}
// }

class ThemeState {
	// 1. Default to 'dark' if nothing is found in localStorage
	current = $state(browser ? localStorage.getItem('theme') || 'light' : 'light');

	constructor() {
		// 2. Immediately apply the theme to the document on startup
		if (browser) {
			this.applyTheme(this.current);
		}
	}

	toggle() {
		// 3. Simplified toggle logic
		this.current = this.current === 'light' ? 'dark' : 'light';
		if (browser) {
			localStorage.setItem('theme', this.current);
			this.applyTheme(this.current);
		}
	}

	private applyTheme(t: string) {
		if (t === 'dark') {
			document.documentElement.setAttribute('data-theme', 'dark');
		} else {
			// Ensure it's removed if light, so the default light CSS kicks in
			document.documentElement.removeAttribute('data-theme');
		}
	}
}

export const theme = new ThemeState();
