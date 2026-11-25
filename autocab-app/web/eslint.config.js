// ESLint (flat config) of the app web part, same rules as the portal.
// Local rules enforce bo-nhan-dien.md section 7: no hex colours outside src/brand/, and
// imports only from the allow list below (no second UI or icon library).
import js from '@eslint/js'
import globals from 'globals'
import pluginVue from 'eslint-plugin-vue'
import tseslint from 'typescript-eslint'

// Packages app code may import (handbook 06-chat-luong-code.md section 3). A new one goes
// into the handover checklist (HANDOVER.md) for the AIOps team to approve.
const ALLOWED_PACKAGES = new Set([
  '@tanstack/vue-query',
  '@vueuse/core',
  'class-variance-authority',
  'clsx',
  'openapi-fetch',
  'reka-ui',
  'tailwind-merge',
  'vue',
  'vue-router',
  'vue-sonner',
])
// Tooling files may also import these.
const TOOLING_PACKAGES = new Set([
  '@eslint/js',
  '@tailwindcss/vite',
  '@vitejs/plugin-vue',
  '@vue/test-utils',
  'eslint-plugin-vue',
  'globals',
  'typescript-eslint',
  'unplugin-icons',
  'vite',
  'vitest',
])

const HEX = /(?<![\w&#/-])#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4})(?![\w-])/g

function packageName(source) {
  const parts = source.split('/')
  return source.startsWith('@') ? parts.slice(0, 2).join('/') : parts[0]
}

const aiops = {
  rules: {
    'no-hex-color': {
      meta: { type: 'problem', messages: { hex: 'Hex colour {{value}}: use a brand token (src/brand/tokens.css).' } },
      create(context) {
        return {
          Program() {
            const text = context.sourceCode.text
            for (const match of text.matchAll(HEX)) {
              const loc = context.sourceCode.getLocFromIndex(match.index)
              context.report({ loc, messageId: 'hex', data: { value: match[0] } })
            }
          },
        }
      },
    },
    'allowed-imports': {
      meta: {
        type: 'problem',
        schema: [{ type: 'object', properties: { tooling: { type: 'boolean' } }, additionalProperties: false }],
        messages: {
          denied: "Import of '{{name}}' is not in the allow list of eslint.config.js (add it to HANDOVER.md for the AIOps team).",
          reka: "Import reka-ui only in src/components/ui; pages use the components from '@/components/ui/...'.",
        },
      },
      create(context) {
        const tooling = context.options[0]?.tooling === true
        const file = context.filename.replaceAll('\\', '/')
        return {
          ImportDeclaration(node) {
            const source = String(node.source.value)
            if (/^(\.|@\/|~icons\/|node:)/.test(source)) return
            const name = packageName(source)
            if (name === 'reka-ui' && !file.includes('/src/components/ui/')) {
              context.report({ node, messageId: 'reka' })
              return
            }
            if (ALLOWED_PACKAGES.has(name) || (tooling && TOOLING_PACKAGES.has(name))) return
            context.report({ node, messageId: 'denied', data: { name } })
          },
        }
      },
    },
  },
}

export default tseslint.config(
  { ignores: ['dist/**', 'node_modules/**', 'coverage/**', 'src/api/schema*.d.ts'] },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  ...pluginVue.configs['flat/recommended'],
  {
    files: ['**/*.vue'],
    languageOptions: { parserOptions: { parser: tseslint.parser, extraFileExtensions: ['.vue'] } },
  },
  {
    languageOptions: { globals: { ...globals.browser }, ecmaVersion: 'latest', sourceType: 'module' },
    plugins: { aiops },
    rules: {
      'no-inline-comments': 'error',
      'aiops/no-hex-color': 'error',
      'aiops/allowed-imports': 'error',
      'vue/multi-word-component-names': 'off',
      'vue/max-attributes-per-line': 'off',
      'vue/singleline-html-element-content-newline': 'off',
      'vue/html-self-closing': 'off',
      'vue/html-indent': 'off',
      'vue/html-closing-bracket-newline': 'off',
      'vue/multiline-html-element-content-newline': 'off',
      '@typescript-eslint/no-unused-vars': ['error', { argsIgnorePattern: '^_', varsIgnorePattern: '^_' }],
    },
  },
  {
    // Brand files hold the colour values; shadcn-vue components are generated code.
    files: ['src/brand/**'],
    rules: { 'aiops/no-hex-color': 'off' },
  },
  {
    // The contrast test checks the token values themselves (spec brand-do, Dot 1).
    files: ['tests/unit/brand-contrast.spec.ts'],
    rules: { 'aiops/no-hex-color': 'off' },
  },
  {
    files: ['src/components/ui/**'],
    rules: { 'vue/require-default-prop': 'off', 'vue/attribute-hyphenation': 'off' },
  },
  {
    files: ['*.config.{js,ts}', 'scripts/**', 'tests/**'],
    languageOptions: { globals: { ...globals.node } },
    rules: { 'aiops/allowed-imports': ['error', { tooling: true }] },
  },
)
