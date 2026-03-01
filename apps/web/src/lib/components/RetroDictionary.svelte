<!-- <script lang="ts">
	interface Phonetic {
		text: string;
		audio?: string;
	}

	interface Definition {
		definition: string;
		example?: string;
	}

	interface Meaning {
		part_of_speech: string;
		definitions: Definition[];
		synonyms: string[];
		antonyms: string[];
	}

	interface License {
		name: string;
		url: string;
	}

	interface DictionaryEntry {
		word: string;
		phonetic?: string;
		phonetics: Phonetic[];
		meanings: Meaning[];
		license: License;
		source_url: string;
	}

	interface Props {
		data: DictionaryEntry;
		accentColor?: 'blue' | 'green' | 'red' | 'yellow';
	}

	let { data, accentColor = 'blue' }: Props = $props();

	const colorClasses = {
		blue: 'var(--accent-blue)',
		green: 'var(--accent-green)',
		red: 'var(--accent-red)',
		yellow: 'var(--accent-yellow)'
	};

	// Audio signal handler
	function playAudio(url: string | undefined) {
		if (!url) return;
		const audio = new Audio(url);
		audio.play().catch((err) => console.error('SIGNAL_INTERRUPTED:', err));
	}

	// Filtering Logic: Only Noun/Verb, 4 defs max, 5 syn/ant max
	const displayMeanings = $derived(
		data.meanings
			.filter((m) => m.part_of_speech === 'noun' || m.part_of_speech === 'verb')
			.map((m) => ({
				...m,
				definitions: m.definitions.slice(0, 4),
				synonyms: m.synonyms.slice(0, 5),
				antonyms: m.antonyms.slice(0, 5)
			}))
	);
	const audioPhonetic = $derived(data.phonetics.find((p) => p.audio));
</script>

<div class="dict-container" style:--dict-accent={colorClasses[accentColor]}>
	<div class="pixel-lines"></div>

	<div class="dictionary-entry">
		<div class="entry-header">
			<div class="word-meta">
				<h1 class="word">{data.word.toUpperCase()}</h1>
				{#if audioPhonetic?.text}
					<span class="phonetic">{audioPhonetic.text}</span>
				{:else if data.phonetic}
					<span class="phonetic">{data.phonetic}</span>
				{/if}
			</div>

			{#if audioPhonetic?.audio}
				<button
					class="audio-signal-btn"
					onclick={() => playAudio(audioPhonetic.audio)}
					title="PLAY_PHONETIC_SIGNAL"
				>
					<svg viewBox="0 0 24 24" fill="currentColor"><path d="M8 5v14l11-7z" /></svg>
				</button>
			{/if}
		</div>

		<div class="meanings-content custom-scrollbar">
			{#each displayMeanings as meaning}
				<div class="meaning-section">
					<div class="pos-tag">{meaning.part_of_speech}</div>

					<ul class="definition-list">
						{#each meaning.definitions as def}
							<li class="definition-item">
								<p class="definition-text">{def.definition}</p>
								{#if def.example}
									<p class="example-text">"{def.example}"</p>
								{/if}
							</li>
						{/each}
					</ul>

					<div class="relational-grid">
						{#if meaning.synonyms.length > 0}
							<div class="tag-cloud">
								<span class="label">SYNONYMS:</span>
								<span class="items">{meaning.synonyms.join(', ')}</span>
							</div>
						{/if}
						{#if meaning.antonyms.length > 0}
							<div class="tag-cloud">
								<span class="label">ANTONYMS:</span>
								<span class="items">{meaning.antonyms.join(', ')}</span>
							</div>
						{/if}
					</div>
				</div>
			{/each}
		</div>

		<div class="footer-group">
			<div class="license-block">
				{#if data.license}
					<a href={data.license.url} target="_blank" rel="noopener noreferrer" class="license-tag">
						LIC: {data.license.name}
					</a>
				{/if}
			</div>
		</div>
	</div>
</div>

<style>
	.dict-container {
		width: 100%;
		background: var(--bg-primary);
		box-sizing: border-box;
		border: 3px solid var(--border-color);
		border-radius: 12px;
		padding: 1.5rem;
		position: relative;
		overflow: hidden;
		display: flex;
		flex-direction: column;
		/*max-height: 600px;*/
		margin-bottom: 2rem;
		box-shadow: 8px 8px 0 var(--shadow-color);
	}

	.pixel-lines {
		position: absolute;
		inset: 0;
		background: linear-gradient(rgba(18, 16, 16, 0) 50%, rgba(0, 0, 0, 0.05) 50%);
		background-size: 100% 4px;
		pointer-events: none;
		z-index: 10;
	}

	.dictionary-entry {
		margin-bottom: 2.5rem;
		border-bottom: 1px solid rgba(255, 255, 255, 0.05);
		padding-bottom: 1.5rem;
	}

	.entry-header {
		border-bottom: 2px dashed var(--border-color);
		padding-bottom: 1rem;
		margin-bottom: 1rem;
		display: flex;
		justify-content: space-between;
		align-items: center;
	}

	.word {
		font-family: 'Courier New', monospace;
		font-size: 2.5rem;
		font-weight: 900;
		color: var(--dict-accent);
		text-shadow: 2px 2px 0px var(--shadow-color);
		margin: 0;
	}

	.phonetic {
		font-family: monospace;
		color: var(--text-muted);
		font-size: 1.1rem;
		display: block;
		opacity: 0.8;
		letter-spacing: 1px;
	}

	.audio-signal-btn {
		background: var(--bg-secondary);
		border: 1px solid var(--border-color);
		border-bottom: 3px solid var(--shadow-color);
		border-radius: 4px;
		padding: 6px 10px;
		display: flex;
		align-items: center;
		gap: 6px;
		color: var(--text-primary);
		cursor: pointer;
		transition: all 0.1s;
		z-index: 20;
	}

	.audio-signal-btn:active {
		transform: translateY(2px);
		border-bottom-width: 1px;
	}
	.audio-signal-btn svg {
		width: 20px;
		height: 20px;
		color: var(--dict-accent);
	}

	.pos-tag {
		display: inline-block;
		background: var(--dict-accent);
		color: var(--bg-primary);
		padding: 2px 8px;
		font-size: 12px;
		font-weight: bold;
		text-transform: uppercase;
		border-radius: 4px;
		margin-bottom: 0.75rem;
		margin-top: 0.75rem;
	}

	.definition-item {
		margin-bottom: 0.8rem;
		padding-left: 1.5rem;
		position: relative;
	}
	.definition-item::before {
		content: '>';
		position: absolute;
		left: 0;
		color: var(--dict-accent);
		font-weight: bold;
	}

	.definition-text {
		color: var(--text-primary);
		font-size: 0.95rem;
		line-height: 1.4;
		margin: 0;
	}
	.example-text {
		color: var(--text-muted);
		font-size: 0.85rem;
		font-style: italic;
		margin-top: 0.3rem;
	}

	.relational-grid {
		display: flex;
		flex-direction: column;
		gap: 4px;
		margin-top: 0.75rem;
	}

	.tag-cloud {
		font-size: 12px;
		font-family: monospace;
		color: var(--text-muted);
	}
	.tag-cloud .label {
		color: var(--dict-accent);
		font-weight: bold;
		margin-right: 4px;
	}

	.footer-group {
		display: flex;
		flex-direction: column;
		align-items: flex-end;
		gap: 6px;
		margin-top: 1.5rem;
	}

	.license-tag {
		font-size: 10px;
		color: var(--text-muted);
		text-decoration: none;
		background: var(--bg-secondary);
		padding: 4px 10px;
		border: 1px solid var(--border-color);
		border-radius: 4px;
		font-family: monospace;
	}

	.custom-scrollbar::-webkit-scrollbar {
		width: 8px;
	}
	.custom-scrollbar::-webkit-scrollbar-track {
		background: var(--bg-secondary);
	}
	.custom-scrollbar::-webkit-scrollbar-thumb {
		background: var(--border-color);
		border-radius: 4px;
	}
	.custom-scrollbar::-webkit-scrollbar-thumb:hover {
		background: var(--dict-accent);
	}
</style> -->
<script lang="ts">
	interface Phonetic {
		text: string;
		audio?: string;
	}

	interface Definition {
		definition: string;
		example?: string | null;
	}

	interface Meaning {
		part_of_speech: string;
		definitions: Definition[];
		synonyms: string[];
		antonyms: string[];
	}

	interface License {
		name: string;
		url: string;
	}

	interface DictionaryEntry {
		word: string;
		phonetic?: string;
		phonetics: Phonetic[];
		meanings: Meaning[];
		license: License;
		source_url: string | null;
	}

	interface Props {
		data: DictionaryEntry;
		accentColor?: 'blue' | 'green' | 'red' | 'yellow';
	}

	let { data, accentColor = 'blue' }: Props = $props();

	const colorClasses = {
		blue: 'var(--accent-blue)',
		green: 'var(--accent-green)',
		red: 'var(--accent-red)',
		yellow: 'var(--accent-yellow)'
	};

	function playAudio(url: string | undefined) {
		if (!url) return;
		const audio = new Audio(url);
		audio.play().catch((err) => console.error('SIGNAL_INTERRUPTED:', err));
	}

	const displayMeanings = $derived(
		data.meanings
			.filter((m) => m.part_of_speech === 'noun' || m.part_of_speech === 'verb')
			.map((m) => ({
				...m,
				definitions: m.definitions.slice(0, 6),
				synonyms: m.synonyms.slice(0, 5),
				antonyms: m.antonyms.slice(0, 5)
			}))
	);

	const audioPhonetic = $derived(data.phonetics.find((p) => p.audio));
</script>

<div class="dict-container" style:--dict-accent={colorClasses[accentColor]}>
	<div class="pixel-lines"></div>

	<div class="entry-header">
		<div class="word-meta">
			<h1 class="word">{data.word.toUpperCase()}</h1>
			{#if audioPhonetic?.text}
				<span class="phonetic">{audioPhonetic.text}</span>
			{:else if data.phonetic}
				<span class="phonetic">{data.phonetic}</span>
			{/if}
		</div>

		{#if audioPhonetic}
			<button
				class="audio-signal-btn"
				onclick={() => {
					playAudio(audioPhonetic.audio);
				}}
				title="PLAY_PHONETIC_SIGNAL"
			>
				<svg viewBox="0 0 24 24" fill="currentColor"><path d="M8 5v14l11-7z" /></svg>
			</button>
		{/if}
	</div>

	<div class="scroll-viewport custom-scrollbar">
		<div class="meanings-content">
			{#each displayMeanings as meaning}
				<div class="meaning-section">
					<div class="pos-tag">{meaning.part_of_speech}</div>

					<ul class="definition-list">
						{#each meaning.definitions as def}
							<li class="definition-item">
								<p class="definition-text">{def.definition}</p>
								{#if def.example}
									<p class="example-text">"{def.example}"</p>
								{/if}
							</li>
						{/each}
					</ul>
					{#if meaning.synonyms.length > 0 || meaning.antonyms.length > 0}
						<div class="relational-grid">
							{#if meaning.synonyms.length > 0}
								<div class="tag-group">
									<span class="label">SYNONYMS:</span>
									<div class="tag-list">
										{#each meaning.synonyms as syn}
											<span class="tag-item">{syn}</span>
										{/each}
									</div>
								</div>
							{/if}

							{#if meaning.antonyms.length > 0}
								<div class="tag-group">
									<span class="label">ANTONYMS:</span>
									<div class="tag-list">
										{#each meaning.antonyms as ant}
											<span class="tag-item">{ant}</span>
										{/each}
									</div>
								</div>
							{/if}
						</div>
					{/if}
				</div>
			{/each}
		</div>
	</div>

	<div class="footer-group">
		<div class="license-block">
			{#if data.license}
				<a href={data.license.url} target="_blank" rel="noopener noreferrer" class="license-tag">
					LIC: {data.license.name}
				</a>
			{/if}
		</div>
		<div class="copyright-mark">© WIKTIONARY_CORE</div>
	</div>
</div>

<style>
	/* ... (Previous dict-container, header, and definition styles remain the same) ... */
	.dict-container {
		width: 100%;
		max-height: 550px;
		display: flex;
		flex-direction: column;
		box-sizing: border-box;
		background: var(--bg-primary);
		border: 3px solid var(--border-color);
		border-radius: 12px;
		padding: 1.5rem;
		position: relative;
		overflow: hidden;
		box-shadow: 8px 8px 0 var(--shadow-color);
		margin-bottom: 2rem;
		font-family: 'Courier New', monospace;
	}

	.pixel-lines {
		position: absolute;
		inset: 0;
		background: linear-gradient(rgba(18, 16, 16, 0) 50%, rgba(0, 0, 0, 0.05) 50%);
		background-size: 100% 4px;
		pointer-events: none;
		z-index: 10;
	}

	.entry-header {
		flex-shrink: 0;
		border-bottom: 2px dashed var(--border-color);
		padding-bottom: 1rem;
		margin-bottom: 1rem;
		display: flex;
		justify-content: space-between;
		align-items: center;
		position: relative;
		z-index: 15;
	}

	.word {
		font-size: 2.2rem;
		font-weight: 900;
		color: var(--dict-accent);
		margin: 0;
		line-height: 1;
	}
	.phonetic {
		color: var(--text-muted);
		font-size: 1rem;
		display: block;
		margin-top: 4px;
	}

	.audio-signal-btn {
		background: var(--bg-secondary);
		border: 2px solid var(--border-color);
		border-radius: 6px;
		padding: 6px 12px;
		display: flex;
		align-items: center;
		gap: 8px;
		color: var(--text-primary);
		cursor: pointer;
		font-size: 10px;
		font-weight: bold;
	}

	.audio-signal-btn svg {
		width: 16px;
		height: 16px;
		color: var(--dict-accent);
	}

	.scroll-viewport {
		flex: 1;
		overflow-y: auto;
		padding-right: 12px;
		position: relative;
		z-index: 15;
	}

	.meaning-section {
		margin-bottom: 2rem;
	}
	.pos-tag {
		display: inline-block;
		background: var(--dict-accent);
		color: var(--bg-primary);
		padding: 2px 10px;
		font-size: 11px;
		font-weight: bold;
		text-transform: uppercase;
		border-radius: 4px;
		margin-bottom: 1rem;
	}

	.definition-list {
		list-style: none;
		padding: 0;
		margin: 0;
	}
	.definition-item {
		margin-bottom: 0.8rem;
		padding-left: 1.5rem;
		position: relative;
	}
	.definition-item::before {
		content: '>';
		position: absolute;
		left: 0;
		color: var(--dict-accent);
		font-weight: bold;
	}

	.definition-text {
		color: var(--text-primary);
		font-size: 0.95rem;
		line-height: 1.4;
		margin: 0;
	}
	.example-text {
		color: var(--text-muted);
		font-size: 0.85rem;
		font-style: italic;
		margin-top: 0.3rem;
		opacity: 0.8;
	}

	/* --- NEW STYLES FOR SYNONYMS/ANTONYMS --- */
	.relational-grid {
		display: flex;
		flex-direction: column;
		gap: 12px;
		margin-top: 1.5rem;
		padding: 10px;
		background: var(--bg-tertiary);
		border-radius: 6px;
		border: 1px solid rgba(255, 255, 255, 0.05);
	}

	.tag-group {
		display: flex;
		flex-direction: column;
		gap: 6px;
	}

	.tag-group .label {
		font-size: 12px;
		font-weight: bold;
		color: var(--dict-accent);
		letter-spacing: 1px;
		opacity: 0.9;
	}

	.tag-list {
		display: flex;
		flex-wrap: wrap;
		gap: 8px;
	}

	.tag-item {
		font-size: 12px;
		background: var(--dict-accent);
		color: var(--bg-primary);
		padding: 1px 8px;
		border-radius: 3px;
		font-weight: bold;
		text-transform: lowercase;
		box-shadow: 2px 2px 0px rgba(0, 0, 0, 0.3);
	}

	/* --- FOOTER STYLES --- */
	.footer-group {
		flex-shrink: 0;
		border-top: 1px solid rgba(255, 255, 255, 0.1);
		margin-top: 1rem;
		padding-top: 1rem;
		display: flex;
		justify-content: space-between;
		align-items: flex-end;
		position: relative;
		z-index: 15;
	}

	/*.timestamp {
		font-size: 10px;
		color: var(--text-muted);
	}*/
	.license-tag {
		font-size: 10px;
		color: var(--dict-accent);
		text-decoration: none;
		border: 1px solid var(--dict-accent);
		padding: 2px 6px;
		border-radius: 3px;
	}
	.copyright-mark {
		font-size: 11px;
		font-weight: bold;
		color: var(--dict-accent);
		opacity: 0.8;
	}

	.custom-scrollbar::-webkit-scrollbar {
		width: 4px;
	}
	.custom-scrollbar::-webkit-scrollbar-track {
		background: var(--bg-secondary);
	}
	.custom-scrollbar::-webkit-scrollbar-thumb {
		background: var(--dict-accent);
	}
</style>
