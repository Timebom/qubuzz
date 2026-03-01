# seri-web

Frontend layer for the **SERI** project — a retro-styled web interface built with SvelteKit for intelligent search and research.

`seri-web` provides a clean, responsive UI with theme switching (light/dark), real-time search results, and specialized displays for dictionary definitions, math solutions, Wikipedia infoboxes, and YouTube videos. It integrates with `seri-api` for backend data fetching and uses Svelte stores for reactive state management.

## Features

- Retro-themed UI with Tailwind CSS and custom styles
- Search bar with mode selection (general, dictionary, advanced)
- Dynamic result rendering: Search items, videos, dictionary cards, math steps, infoboxes
- Loading states with spinners and error handling
- Theme toggle (light/dark) with localStorage persistence
- Responsive layout with grids and containers
- API integration for search, Wikipedia, YouTube, math, dictionary
- Prerendering and trailing slash support

## Directory Structure

```text
seri-web/
├── src/
│   ├── lib/
│   │   ├── components/     # UI components (e.g., SearchBar.svelte, RetroDictionary.svelte)
│   │   ├── stores/         # Svelte stores (search.svelte.ts, math.svelte.ts, etc.)
│   │   └── ...             # Other libs (e.g., baseUrl)
│   ├── routes/
│   │   ├── +layout.svelte  # Root layout
│   │   └── +page.svelte    # Main search page
├── app.css                 # Global Tailwind theme
├── app.html                # HTML template
└── layout.css              # Tailwind imports/plugins
```

## Main Modules & Purpose

| File                     | Main Responsibility                                                                 | Key Exports / Classes                                 |
|--------------------------|--------------------------------------------------------------------------------------|-------------------------------------------------------|
| `+layout.svelte`         | App shell with theme button and max-width container                                 | -                                                     |
| `+page.svelte`           | Core search page with UI components, result rendering, and store subscriptions       | -                                                     |
| `stores/search.svelte.ts`| General search state: query, results, loading, modes (general/dictionary/advanced)  | `searchStore`                                         |
| `stores/math.svelte.ts`  | Math solver state: input, results, steps, LaTeX, evaluation                         | `mathStore`                                           |
| `stores/wikipedia.svelte.ts` | Wikipedia state: queries, infoboxes, summaries                                  | `wikipediaStore`                                      |
| `stores/youtube.svelte.ts`| YouTube state: video searches, details, pagination                                  | `youtubeStore`                                        |
| `stores/theme.svelte.ts` | Theme management: toggle light/dark, persistence                                    | `theme`                                               |
| `app.css`                | Custom Tailwind theme with retro accents, buttons, cards                            | -                                                     |
| `app.html`               | Base HTML with SvelteKit placeholders                                               | -                                                     |
| `layout.css`             | Tailwind forms/typography plugins                                                   | -                                                     |

## Quick Examples

### Running the App

```bash
# Install dependencies
npm install

# Development mode
npm run dev

# Build for production
npm run build

# Preview production build
npm run preview
```

### Theme Toggle (in +layout.svelte)

```svelte
<ThemeButton />  <!-- Toggles light/dark mode -->
```

### Search Usage (in +page.svelte)

```svelte
<SearchBar on:search={handleSearch} />  <!-- Triggers API calls and updates stores -->
```

### Result Rendering

```svelte
{#each searchStore.state.results as result}
  {#if result.type === 'dictionary'}
    <RetroDictionary {result} />
  {:else if result.type === 'general'}
    <SearchItem {result} />
  {/if}
{/each}
```

## License

Apache License 2.0  
© 2025 Timebom (Shvet Saravade)
