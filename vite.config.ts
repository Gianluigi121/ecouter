import { sites } from '@openai/sites-vite-plugin';
import tailwindcss from '@tailwindcss/postcss';
import vinext from 'vinext';
import { defineConfig } from 'vite';
import hostingConfig from './.openai/hosting.json';

const SITE_CREATOR_PLACEHOLDER_DATABASE_ID =
  '00000000-0000-4000-8000-000000000000';

const { d1, r2 } = hostingConfig;

// macOS Seatbelt blocks FSEvents, so Codex previews need polling for HMR.
const isCodexSeatbeltSandbox = process.env.CODEX_SANDBOX === 'seatbelt';

// These files are generated in large batches while audio alignment is running.
// Watching every rewritten cue file can repeatedly reload the server runtime and
// eventually overflow vinext's request-scope stack. They are fetched by the
// client at runtime, so HMR does not need to watch them.
const generatedMediaWatchIgnores = [
  '**/public/audio/dictation/**',
  '**/public/data/episodes/**',
  '**/public/data/dictation/generated/**',
  '**/public/data/youtube/**',
  '**/data/episodes-source.json',
  '**/data/episodes-fr-source.json',
  '**/data/french-realignment-required.json',
  '**/data/dictation/english-cache.json',
  '**/models/**',
];

const localBindingConfig = {
  main: 'vinext/server/fetch-handler',
  compatibility_flags: ['nodejs_compat'],
  d1_databases: d1
    ? [
        {
          binding: d1,
          database_name: 'site-creator-d1',
          database_id: SITE_CREATOR_PLACEHOLDER_DATABASE_ID,
        },
      ]
    : [],
  r2_buckets: r2
    ? [
        {
          binding: r2,
          bucket_name: 'site-creator-r2',
        },
      ]
    : [],
};

export default defineConfig(async () => {
  // Keep Wrangler and Miniflare state project-local. These are non-secret tool
  // settings; application environment belongs in ignored `.env*` files.
  process.env.WRANGLER_WRITE_LOGS ??= 'false';
  process.env.WRANGLER_LOG_PATH ??= '.wrangler/logs';
  process.env.MINIFLARE_REGISTRY_PATH ??= '.wrangler/registry';

  // Wrangler snapshots its log path while the Cloudflare plugin is imported.
  const { cloudflare } = await import('@cloudflare/vite-plugin');

  return {
    css: { postcss: { plugins: [tailwindcss()] } },
    server: {
      watch: isCodexSeatbeltSandbox
        ? {
            useFsEvents: false,
            usePolling: true,
            ignored: generatedMediaWatchIgnores,
          }
        : { ignored: generatedMediaWatchIgnores },
    },
    plugins: [
      vinext(),
      sites(),
      cloudflare({
        viteEnvironment: { name: 'rsc', childEnvironments: ['ssr'] },
        config: localBindingConfig,
        // The site does not use Worker debugging during local previews. Keeping
        // the inspector disabled avoids exposing a debug socket and makes the
        // preview reliable in restricted local environments.
        inspectorPort: false,
      }),
    ],
  };
});
