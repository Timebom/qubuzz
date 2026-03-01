import { browser } from '$app/environment';

class ThemeState {
	current = $state(browser ? localStorage.getItem('theme') || 'light' : 'light');

	toggle() {
		this.current = this.current === 'light' ? 'dark' : 'light';
		if (browser) {
			localStorage.setItem('theme', this.current);
			if (this.current === 'dark') {
				document.documentElement.setAttribute('data-theme', 'dark');
			} else {
				document.documentElement.removeAttribute('data-theme');
			}
		}
	}
}

export const theme = new ThemeState();
