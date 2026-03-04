<script lang="ts">
	import markdownit from 'markdown-it';
	import RetroButton from './RetroButton.svelte';

	interface Props {
		isOpen: boolean;
		title: string | null;
		content: string;
		onclose: () => void;
		url: string | null;
	}

	let { isOpen, title = 'DOCUMENT_VIEWER.EXE', content, onclose, url = null }: Props = $props();

	// Initialize markdown-it with options
	const md = new markdownit({
		html: true, // Allow HTML tags in source
		linkify: true, // Autoconvert URL-like text to links
		typographer: true // Enable smartquotes and other replacements
	});

	// Customizing the Link Renderer
	md.renderer.rules.link_open = (tokens, idx, options, env, self) => {
		// Add a class for CSS styling
		tokens[idx].attrPush(['class', 'retro-link']);
		// Ensure links open in a new tab
		tokens[idx].attrPush(['target', '_blank']);
		tokens[idx].attrPush(['rel', 'noopener noreferrer']);

		// Add a visual prefix [🔗] or [↗] before the link text
		return `<span class="link-wrapper"><span class="link-icon">[↗]</span>${self.renderToken(tokens, idx, options)}`;
	};

	md.renderer.rules.link_close = (tokens, idx, options, env, self) => {
		return `${self.renderToken(tokens, idx, options)}</span>`;
	};

	// Convert markdown to HTML reactively
	let htmlContent = $derived(md.render(content || ''));
	let dialogRef: HTMLDialogElement;

	$effect(() => {
		if (isOpen) {
			dialogRef?.showModal();
			document.body.style.overflow = 'hidden';
		} else {
			dialogRef?.close();
			document.body.style.overflow = 'auto';
		}
		return () => {
			document.body.style.overflow = 'auto';
		};
	});
</script>

<dialog
	bind:this={dialogRef}
	class="markdown-dialog"
	onclick={(e) => e.target === dialogRef && onclose()}
>
	<div
		class="window-container"
		role="dialog"
		tabindex="-1"
		onclick={(e) => e.stopPropagation()}
		onkeydown={(e) => e.stopPropagation()}
	>
		<div class="window-header">
			<h2 class="window-title">{title}</h2>
			<button class="close-btn" onclick={onclose}>[X]</button>
		</div>

		<div class="window-content custom-scrollbar">
			<article class="markdown-body">
				{@html htmlContent}
			</article>
		</div>

		<div class="window-footer">
			{#if url != null}
				<RetroButton
					type="blue"
					onclick={() => {
						window.open(url, '_blank');
					}}><span>{url}</span></RetroButton
				>
			{/if}
			<!-- <span class="text-[12px]">Link: <a href={url}>{url}</a></span> -->
		</div>
	</div>
</dialog>

<style>
	.markdown-dialog {
		background: transparent;
		border: none;
		padding: 0;
		outline: none;
		margin: auto;
	}

	.markdown-dialog::backdrop {
		background: rgba(0, 0, 0, 0.8);
		backdrop-filter: blur(4px);
	}

	.window-container {
		width: 85vw;
		max-width: 900px;
		max-height: 85vh;
		background: var(--bg-primary);
		border: 3px solid var(--border-color);
		box-shadow: 12px 12px 0px var(--shadow-color);
		display: flex;
		flex-direction: column;
		overflow: hidden;
		position: relative;
	}

	.window-header {
		background: var(--bg-secondary);
		padding: 0.75rem 1rem;
		border-bottom: 2px solid var(--border-color);
		display: flex;
		align-items: center;
		justify-content: space-between;
		flex-shrink: 0;
	}

	.window-title {
		font-family: 'JetBrains Mono', monospace;
		font-size: 12px;
		font-weight: bold;
		color: var(--accent-yellow);
		letter-spacing: 1px;
	}

	.window-content {
		flex-grow: 1;
		padding: 2rem;
		overflow-y: auto;
		background: linear-gradient(to bottom, rgba(255, 255, 255, 0.02), transparent);
	}

	/* MARKDOWN-IT STYLING */
	.markdown-body {
		font-family: 'JetBrains Mono', monospace;
		color: var(--text-primary);
		line-height: 1.6;
	}

	.markdown-body :global(h1) {
		color: var(--accent-blue);
		font-size: 1.8rem;
		border-bottom: 1px solid var(--border-color);
		margin: 1.5rem 0 1rem;
	}
	.markdown-body :global(h2) {
		color: var(--accent-green);
		font-size: 1.4rem;
		margin: 1.5rem 0 1rem;
	}
	.markdown-body :global(p) {
		margin-bottom: 1rem;
		opacity: 0.9;
	}

	/* Tables (Enabled by markdown-it) */
	.markdown-body :global(table) {
		width: 100%;
		border-collapse: collapse;
		margin: 1.5rem 0;
		font-size: 0.85rem;
		border: 1px solid var(--border-color);
	}
	.markdown-body :global(th) {
		background: var(--bg-secondary);
		color: var(--accent-yellow);
		padding: 8px;
		border: 1px solid var(--border-color);
	}
	.markdown-body :global(td) {
		padding: 8px;
		border: 1px solid var(--border-color);
	}

	.markdown-body :global(code) {
		background: rgba(0, 0, 0, 0.4);
		padding: 2px 6px;
		border-radius: 4px;
		color: var(--accent-yellow);
	}
	.markdown-body :global(pre) {
		background: #000;
		padding: 1rem;
		border: 1px solid var(--border-color);
		border-radius: 4px;
		overflow-x: auto;
		margin: 1rem 0;
	}

	/* Blockquotes */
	.markdown-body :global(blockquote) {
		border-left: 4px solid var(--accent-blue);
		padding-left: 1rem;
		margin: 1.5rem 0;
		font-style: italic;
		color: var(--text-muted);
	}

	.window-footer {
		background: var(--bg-tertiary);
		padding: 0.4rem 1rem;
		border-top: 1px solid var(--border-color);
		display: flex;
		flex-direction: column;
		color: var(--text-muted);
	}

	.close-btn {
		color: var(--accent-red);
		font-weight: bold;
		background: none;
		border: none;
		cursor: pointer;
	}
	.markdown-body :global(.retro-link) {
		color: var(--accent-blue);
		font-weight: 800; /* Makes it Bold */
		text-decoration: none;
		border-bottom: 1px dashed var(--accent-blue);
		transition: all 0.2s ease;
	}

	.markdown-body :global(.retro-link:hover) {
		background: rgba(var(--accent-blue-rgb), 0.05);
		border-bottom: 1px solid var(--accent-blue);
		text-shadow: 0 0 8px var(--accent-blue);
	}

	.markdown-body :global(.link-icon) {
		font-size: 10px;
		margin-right: 4px;
		color: var(--accent-yellow);
		font-weight: normal;
	}

	.markdown-body :global(.link-wrapper) {
		display: inline-flex;
		align-items: center;
		white-space: nowrap;
	}
</style>
